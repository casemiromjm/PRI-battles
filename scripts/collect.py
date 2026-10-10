"""Build the battles collection from the data/input/pt.txt / br.txt URL lists.

Usage:   uv run scripts/collect.py
Output:  data/battles.jsonl   one JSON document per battle:
             {battle_id, name, date, date_source, date_text, location{name, coordinates}, commanders, country,
              source{wikipedia_url, wikipedia_revision, wikidata_revision, retrieved}, unstructured_text}
         data/excluded.jsonl  articles from the lists that are not battles, with the reason
         data/raw/            cached API responses (delete to refetch)

Pipeline:
  1. read the "name -> url" lines from data/input/pt.txt and br.txt
  2. fetch each article from Wikipedia (full text, infobox, Wikidata id)
  3. link each article to its Wikidata item (date, location, participants, ...)
  4. drop the articles that are not battles (see EXCLUDE_TYPES)
  5. write the documents + print collection statistics
"""

"""battle_id: The Wikidata Q-id. Articles with no Wikidata item get wp_<hash> instead, and the summary shows how many.
name: The Wikidata label, falling back to the article title.
date: The point in time, or an ISO interval such as 1822-01-11/1823-03-08 when Wikidata only has start and end dates. It falls back to the Wikipedia infobox text, parsed to the same ISO form ("2 de Julho a 6 de Setembro de 1965" -> 1965-07-02/1965-09-06); null if that text cannot be parsed.
date_source: Where the date came from: "wikidata", "infobox" (parsed text) or null.
date_text: The infobox "Data" text as written in the article.
location.name: Wikidata "location", then "country", then the infobox "Local".
location.coordinates: The battle's own coordinates if it has them, otherwise those of its location. They are [lat, lon], as in your example.
commanders: The people (instance of human) among the Wikidata participants. If there are none, it uses the names linked in the infobox "Comandantes" block.
source: The article URL, the Wikipedia revision and Wikidata revision the record was built from, and when they were downloaded.
unstructured_text: The full cleaned article text."""

import copy
import hashlib
import json
import re
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT = ROOT / "data" / "battles.jsonl"
EXCLUDED = ROOT / "data" / "excluded.jsonl"
INPUTS = {"PT": ROOT / "data" / "input" / "pt.txt", "BR": ROOT / "data" / "input" / "br.txt"}

WP_API = "https://pt.wikipedia.org/w/api.php"
WD_API = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "PRI-battles/0.1 (FEUP PRI course project)"}

# Language preference for Wikidata labels (switch to ("en", "pt") for English names)
LANGS = ("pt", "en")

# Article sections that are not content (everything after them is dropped)
STOP_SECTIONS = ("referência", "bibliografia", "ver também", "ligações externas", "notas", "fontes")

LINE = re.compile(r"^(?P<name>.+?) -> (?P<url>https?://\S+)$")

# Wikidata "instance of" (P31) values of articles in the lists that are not battles.
# A deny-list, because many real battles have no P31 or only a generic one ("evento").
EXCLUDE_TYPES = {
    "Q15707521": "fictional battle",
    "Q114342413": "cancelled event",
    "Q14795564": "calendar date (link to a day, not a battle)",
    "Q676324": "fleet (armada), not a battle",
    "Q154278": "general article on resettlement (presúria)",
    "Q198": "war, not a battle",
    "Q63522940": "defensive line, not an event",
}

MONTHS = {
    m: i for i, m in enumerate(
        ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"), start=1)
}

session = requests.Session()
session.headers.update(HEADERS)


def log(msg):
    print(msg, file=sys.stderr)


def retry_after(response, attempt):
    try:
        return int(response.headers["Retry-After"])
    except (KeyError, ValueError):
        return 5 * 2**attempt


def get_json(url, params, retries=6):
    """GET with retries; backs off when the API answers 429 / 5xx."""
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=30)
            if r.status_code in (429, 500, 502, 503, 504):
                wait = retry_after(r, attempt)
                log(f"  HTTP {r.status_code}, waiting {wait}s")
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Gave up after {retries} attempts: {url}")


def cache_read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def cache_write(path, data):
    """Save an API response with the time it was downloaded."""
    data["_retrieved"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def retrieved(data, path):
    """Download time of a cached response (file time for caches written before it was stored)."""
    if data.get("_retrieved"):
        return data["_retrieved"]
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# 1. Input lists
# --------------------------------------------------------------------------
def read_titles():
    """title -> list of country tags ("PT", "BR") of the lists it appears in."""
    titles = {}
    for country, path in INPUTS.items():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = LINE.match(line.strip())
            if not m:
                continue  # summary line, warnings, blank lines
            title = unquote(urlparse(m["url"]).path.removeprefix("/wiki/")).replace("_", " ")
            tags = titles.setdefault(title, [])
            if country not in tags:
                tags.append(country)
    return titles


# --------------------------------------------------------------------------
# 2. Wikipedia articles
# --------------------------------------------------------------------------
def page_cache(title):
    return RAW_DIR / (hashlib.md5(title.encode("utf-8")).hexdigest() + ".json")


def fetch_page(title):
    cache = page_cache(title)
    data = cache_read(cache)
    if data and "revid" in data.get("parse", {}):  # older caches lack the revision: refetch
        return data
    data = get_json(
        WP_API,
        {
            "action": "parse",
            "page": title,
            "prop": "text|properties|revid",
            "format": "json",
            "formatversion": 2,
            "redirects": 1,
        },
    )
    if "parse" in data:  # don't cache errors
        cache_write(cache, data)
    time.sleep(0.1)
    return data


def props_dict(props):
    """The 'properties' field is a list or a dict depending on the API version."""
    if isinstance(props, dict):
        return props
    return {p["name"]: p.get("value", p.get("*")) for p in (props or [])}


def clean(el):
    for s in el.find_all("sup"):
        s.decompose()
    return " ".join(el.get_text(" ", strip=True).split())


def link_texts(el):
    texts = []
    for a in el.find_all("a"):
        t = " ".join(a.get_text(" ", strip=True).split())
        if t and t not in texts:
            texts.append(t)
    return texts


def parse_infobox(soup):
    """Return ({key: text}, {key: [linked names]}) from the article infobox."""
    box = soup.select_one("table.infobox, table.infobox_v2")
    info, links = {}, {}
    if not box:
        return info, links
    current = None  # header of a multi-row block, e.g. "Comandantes"
    for tr in box.find_all("tr"):
        if tr.find_parent("table") is not box:
            continue  # row of a nested table
        cells = tr.find_all(["th", "td"], recursive=False)
        if any(c.select_one("table.navbox-inner, table.navbox, div.navbox") for c in cells):
            current = None  # campaign/navigation box embedded in the infobox, not data
            continue
        if len(cells) == 1:
            text = clean(cells[0])
            if cells[0].name == "th":
                current = text
            elif current and text:
                info[current] = (info.get(current, "") + " " + text).strip()
                links.setdefault(current, []).extend(link_texts(cells[0]))
        elif len(cells) >= 2:
            if cells[0].name == "th":
                key, val = clean(cells[0]), clean(cells[1])
                if key and val:
                    info.setdefault(key, val)
                    links.setdefault(key, []).extend(link_texts(cells[1]))
                current = None
            elif current:
                parts = [clean(c) for c in cells]
                info[current] = " | ".join(p for p in parts if p)
                for c in cells:
                    links.setdefault(current, []).extend(link_texts(c))
    return info, links


def infobox_value(info, *names):
    for key, val in info.items():
        if key.lower() in names:
            return val
    return None


def infobox_commanders(links):
    names = []
    for key, vals in links.items():
        if "comandante" in key.lower():
            names += [v for v in vals if v not in names]
    return names


def extract_text(soup):
    """Plain-text article body (no tables, references or navigation)."""
    root = soup.select_one("div.mw-parser-output") or soup
    for sel in (
        "table", "style", "script", "sup", "figure", "div.navbox", "div.thumb",
        "div.hatnote", "ol.references", "div.reflist", "span.mw-editsection",
    ):
        for t in root.select(sel):
            t.decompose()

    paragraphs = []
    for el in root.find_all(["h2", "p", "li"]):
        if el.name == "h2":
            title = " ".join(el.get_text(" ", strip=True).split()).lower()
            if any(k in title for k in STOP_SECTIONS):
                break
            continue
        if el.name == "li":
            el = copy.copy(el)
            for nested in el.find_all(["ul", "ol"]):
                nested.decompose()
        text = " ".join(el.get_text(" ", strip=True).split())
        if text:
            paragraphs.append(text)
    return "\n\n".join(paragraphs)


def parse_page(data):
    if "parse" not in data:
        return None
    p = data["parse"]
    props = props_dict(p.get("properties"))
    if "disambiguation" in props:
        return None
    soup = BeautifulSoup(p["text"], "html.parser")
    info, links = parse_infobox(soup)  # before extract_text, which removes tables
    return {
        "title": p["title"],
        "revision_id": p.get("revid"),
        "retrieved": data.get("_retrieved"),
        "wikidata_id": props.get("wikibase_item"),
        "text": extract_text(soup),
        "infobox_date": infobox_value(info, "data"),
        "infobox_location": infobox_value(info, "local"),
        "infobox_commanders": infobox_commanders(links),
    }


# --------------------------------------------------------------------------
# 3. Wikidata
# --------------------------------------------------------------------------
def wd_get(ids, props):
    """wbgetentities in batches of 50, cached on disk, polite between requests."""
    ids, out = sorted(ids), {}
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        key = hashlib.md5(("|".join(batch) + props).encode()).hexdigest()
        cache = RAW_DIR / f"wd_{key}.json"
        data = cache_read(cache)
        if data is None:
            data = get_json(
                WD_API,
                {
                    "action": "wbgetentities",
                    "ids": "|".join(batch),
                    "props": props,
                    "languages": "|".join(LANGS),
                    "format": "json",
                },
            )
            if "entities" in data:
                cache_write(cache, data)
            time.sleep(1)
        when = retrieved(data, cache) if cache.exists() else None
        for qid, e in data.get("entities", {}).items():
            out[qid] = {**e, "_retrieved": when}
    return out


def claim_values(entity, pid):
    vals = []
    for c in entity.get("claims", {}).get(pid, []):
        snak = c.get("mainsnak", {})
        if snak.get("snaktype") == "value":
            vals.append(snak["datavalue"]["value"])
    return vals


def entity_ids(entity, pid):
    return [v["id"] for v in claim_values(entity, pid) if isinstance(v, dict) and "id" in v]


def label(entity):
    labels = entity.get("labels", {})
    for lang in LANGS:
        if lang in labels:
            return labels[lang]["value"]
    return None


def fmt_time(v):
    t = v["time"].lstrip("+")[:10]
    precision = v.get("precision", 11)
    return t[:4] if precision <= 9 else t[:7] if precision == 10 else t


def times(entity, pid):
    return [fmt_time(v) for v in claim_values(entity, pid) if isinstance(v, dict) and "time" in v]


def wd_date(entity):
    """Point in time, or an ISO interval 'start/end'."""
    pit = times(entity, "P585")
    if pit:
        return pit[0]
    start, end = times(entity, "P580"), times(entity, "P582")
    if start and end:
        return start[0] if start[0] == end[0] else f"{start[0]}/{end[0]}"
    return (start or end or [None])[0]


def _date_part(text):
    """'2 de julho' -> [None, 7, 2]; '1965' -> [1965, None, None]  ([year, month, day])."""
    year = re.search(r"\b(\d{3,4})\b", text)
    month = next((n for m, n in MONTHS.items() if re.search(rf"\b{m}\b", text)), None)
    day = re.match(r"^(\d{1,2})\b(?!\d)", text.strip())
    return [int(year[1]) if year else None, month, int(day[1]) if day and (month or not year) else None]


def _iso(y, m, d):
    return f"{y:04d}" + (f"-{m:02d}" if m else "") + (f"-{d:02d}" if m and d else "")


def parse_pt_date(text):
    """Infobox date text -> ISO date or interval, like wd_date; None if it has no year.
    '19 — 20 de fevereiro de 1822' -> '1822-02-19/1822-02-20',
    'Julho–Agosto de 1588' -> '1588-07/1588-08'. The left side of a range takes the
    month/year it omits from the right side."""
    if not text:
        return None
    t = re.sub(r"[–—]", "-", text.lower())
    t = re.sub(r"\bc\.\s*|\bcerca de\s*", "", t)
    sides = re.split(r"\s*-\s*|\s+(?:a|e|até|ou)\s+", t, maxsplit=1)
    end = _date_part(sides[-1])
    if end[0] is None:
        return None
    start = _date_part(sides[0]) if len(sides) == 2 else end
    if start[0] is None:  # '2 de julho' -> take the year (and month, if missing) from the end
        start[0] = end[0]
        if start[1] is None:
            start[1] = end[1]
    a, b = _iso(*start), _iso(*end)
    return a if a == b else f"{a}/{b}"


def coordinates(entity):
    for v in claim_values(entity, "P625"):
        if isinstance(v, dict) and "latitude" in v:
            return [v["latitude"], v["longitude"]]
    return None


def is_human(entity):
    return any(v.get("id") == "Q5" for v in claim_values(entity, "P31") if isinstance(v, dict))


def build_records(docs):
    """Return (battle records, excluded articles)."""
    qids = {d["wikidata_id"] for d in docs if d["wikidata_id"]}
    log(f"Fetching {len(qids)} Wikidata items")
    entities = wd_get(qids, "info|claims|labels")  # info: the revision (lastrevid)

    ref_ids = {
        i
        for e in entities.values()
        for pid in ("P276", "P17", "P710")
        for i in entity_ids(e, pid)
    }
    log(f"Fetching {len(ref_ids)} linked items (locations, participants)")
    ref = wd_get(ref_ids, "claims|labels")

    records, excluded = [], []
    for d in docs:
        e = entities.get(d["wikidata_id"]) or {}
        if "missing" in e:
            e = {}
        battle_id = d["wikidata_id"] or "wp_" + hashlib.md5(d["title"].encode()).hexdigest()[:12]

        reasons = [EXCLUDE_TYPES[t] for t in entity_ids(e, "P31") if t in EXCLUDE_TYPES]
        if reasons:
            excluded.append({"battle_id": battle_id, "title": d["title"], "country": d["countries"],
                             "reason": "; ".join(reasons)})
            continue

        # location: place of the battle, else its country; coordinates of the battle itself,
        # else of that place
        loc_ids = entity_ids(e, "P276") or entity_ids(e, "P17")
        loc = ref.get(loc_ids[0], {}) if loc_ids else {}
        loc_name = label(loc) or d["infobox_location"]
        loc_coords = coordinates(e) or coordinates(loc)

        # commanders: human participants on Wikidata, else the links in the Wikipedia infobox
        commanders = []
        for i in entity_ids(e, "P710"):
            p = ref.get(i, {})
            if is_human(p) and label(p) and label(p) not in commanders:
                commanders.append(label(p))
        commanders = commanders or d["infobox_commanders"]

        records.append(
            {
                "battle_id": battle_id,
                "name": label(e) or d["title"],
                "date": wd_date(e) or parse_pt_date(d["infobox_date"]),
                "date_source": "wikidata" if wd_date(e) else "infobox" if parse_pt_date(d["infobox_date"]) else None,
                "date_text": d["infobox_date"],
                "location": {"name": loc_name, "coordinates": loc_coords},
                "commanders": commanders,
                "country": d["countries"],
                "source": {
                    "wikipedia_url": "https://pt.wikipedia.org/wiki/" + d["title"].replace(" ", "_"),
                    "wikipedia_revision": d["revision_id"],
                    "wikidata_revision": e.get("lastrevid"),
                    "retrieved": d["retrieved"],
                },
                "unstructured_text": d["text"],
            }
        )
    return records, excluded


# --------------------------------------------------------------------------
# 4. Output + statistics
# --------------------------------------------------------------------------
def report(records):
    n = len(records)
    words = [len(r["unstructured_text"].split()) for r in records]
    by_country = Counter("+".join(r["country"]) for r in records)
    print(f"\nDocuments:             {n}")
    print(f"By country:            {dict(by_country)}")
    print(f"With Wikidata id:      {sum(r['battle_id'].startswith('Q') for r in records)}")
    print(f"With date:             {sum(bool(r['date']) for r in records)}")
    print(f"With location name:    {sum(bool(r['location']['name']) for r in records)}")
    print(f"With coordinates:      {sum(bool(r['location']['coordinates']) for r in records)}")
    print(f"With commanders:       {sum(bool(r['commanders']) for r in records)}")
    print(f"Words per document:    mean {statistics.mean(words):.0f}, median {statistics.median(words):.0f}, "
          f"min {min(words)}, max {max(words)}")
    print(f"Very short (<100 w):   {sum(w < 100 for w in words)}")


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    titles = read_titles()
    log(f"{len(titles)} unique titles in the lists")

    docs, by_title, skipped = [], {}, []
    for i, (title, countries) in enumerate(titles.items(), start=1):
        log(f"[{i}/{len(titles)}] {title}")
        try:
            doc = parse_page(fetch_page(title))
        except Exception as exc:
            skipped.append((title, str(exc)))
            continue
        if doc is None:
            skipped.append((title, "missing page or disambiguation"))
            continue
        # different list entries can resolve to the same article (redirects, "1ª/2ª Batalha de X")
        if doc["title"] in by_title:
            prev = by_title[doc["title"]]
            prev["countries"] = [c for c in INPUTS if c in prev["countries"] or c in countries]
            continue
        doc["countries"] = list(countries)
        by_title[doc["title"]] = doc
        docs.append(doc)

    records, excluded = build_records(docs)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for path, rows in ((OUT, records), (EXCLUDED, excluded)):
        with path.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    if skipped:
        log(f"\nSkipped {len(skipped)}:")
        for title, reason in skipped:
            log(f"  {title}: {reason}")
    if excluded:
        log(f"\nExcluded {len(excluded)} articles that are not battles (see {EXCLUDED.name}):")
        for x in excluded:
            log(f"  {x['title']}: {x['reason']}")
    report(records)
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()