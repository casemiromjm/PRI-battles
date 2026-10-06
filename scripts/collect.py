"""Build the battles collection from the pt.txt / br.txt URL lists.

Usage:   uv run scripts/collect.py
Output:  data/battles.jsonl   one JSON document per battle:
             {battle_id, name, date, location{name, coordinates}, commanders, country, unstructured_text}
         data/raw/            cached API responses (delete to refetch)

Pipeline:
  1. read the "name -> url" lines from pt.txt and br.txt
  2. fetch each article from Wikipedia (full text, infobox, Wikidata id)
  3. link each article to its Wikidata item (date, location, participants, ...)
  4. write the documents + print collection statistics
"""

"""battle_id: The Wikidata Q-id. Articles with no Wikidata item get wp_<hash> instead, and the summary shows how many.
name: The Wikidata label, falling back to the article title.
date: The point in time, or an ISO interval such as 1822-01-11/1823-03-08 when Wikidata only has start and end dates. It falls back to the Wikipedia infobox text.
location.name: Wikidata "location", then "country", then the infobox "Local".
location.coordinates: The battle's own coordinates if it has them, otherwise those of its location. They are [lat, lon], as in your example.
commanders: The people (instance of human) among the Wikidata participants. If there are none, it uses the names linked in the infobox "Comandantes" block.
unstructured_text: The full cleaned article text."""

import copy
import hashlib
import json
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT = ROOT / "data" / "battles.jsonl"
INPUTS = {"PT": ROOT / "pt.txt", "BR": ROOT / "br.txt"}

WP_API = "https://pt.wikipedia.org/w/api.php"
WD_API = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "PRI-battles/0.1 (FEUP PRI course project)"}

# Language preference for Wikidata labels (switch to ("en", "pt") for English names)
LANGS = ("pt", "en")

# Article sections that are not content (everything after them is dropped)
STOP_SECTIONS = ("referência", "bibliografia", "ver também", "ligações externas", "notas", "fontes")

LINE = re.compile(r"^(?P<name>.+?) -> (?P<url>https?://\S+)$")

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
def fetch_page(title):
    cache = RAW_DIR / (hashlib.md5(title.encode("utf-8")).hexdigest() + ".json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    data = get_json(
        WP_API,
        {
            "action": "parse",
            "page": title,
            "prop": "text|properties",
            "format": "json",
            "formatversion": 2,
            "redirects": 1,
        },
    )
    if "parse" in data:  # don't cache errors
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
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
        if cache.exists():
            data = json.loads(cache.read_text(encoding="utf-8"))
        else:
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
                cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            time.sleep(1)
        out.update(data.get("entities", {}))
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


def coordinates(entity):
    for v in claim_values(entity, "P625"):
        if isinstance(v, dict) and "latitude" in v:
            return [v["latitude"], v["longitude"]]
    return None


def is_human(entity):
    return any(v.get("id") == "Q5" for v in claim_values(entity, "P31") if isinstance(v, dict))


def build_records(docs):
    qids = {d["wikidata_id"] for d in docs if d["wikidata_id"]}
    log(f"Fetching {len(qids)} Wikidata items")
    entities = wd_get(qids, "claims|labels")

    ref_ids = {
        i
        for e in entities.values()
        for pid in ("P276", "P17", "P710")
        for i in entity_ids(e, pid)
    }
    log(f"Fetching {len(ref_ids)} linked items (locations, participants)")
    ref = wd_get(ref_ids, "claims|labels")

    records = []
    for d in docs:
        e = entities.get(d["wikidata_id"]) or {}
        if "missing" in e:
            e = {}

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
                "battle_id": d["wikidata_id"] or "wp_" + hashlib.md5(d["title"].encode()).hexdigest()[:12],
                "name": label(e) or d["title"],
                "date": wd_date(e) or d["infobox_date"],
                "location": {"name": loc_name, "coordinates": loc_coords},
                "commanders": commanders,
                "country": d["countries"],
                "unstructured_text": d["text"],
            }
        )
    return records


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

    records = build_records(docs)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    if skipped:
        log(f"\nSkipped {len(skipped)}:")
        for title, reason in skipped:
            log(f"  {title}: {reason}")
    report(records)
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()