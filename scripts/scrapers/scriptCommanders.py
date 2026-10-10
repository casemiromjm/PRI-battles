"""Build a commanders collection from the "commanders" field of data/battles.jsonl.

Usage:   uv run scripts/scrapers/scriptCommanders.py     (run scripts/collect.py first)
Output:  data/commanders.jsonl   one JSON document per commander:
             {commander_id, name, resolved_by, description, birth_date, death_date, citizenship,
              wikipedia_url, summary, source{wikipedia_revision, wikidata_revision, retrieved},
              battles: [{battle_id, name, date, summary}]}

resolved_by:  how the commander was linked to Wikidata: "wikidata participant", "infobox link",
              "wikidata search", or null (no Wikidata item; commander_id is name_<hash>)

Pipeline:
  1. find the Wikidata item of each battle's commanders: the human participants (P710) of the
     battle, as collect.py does; commanders that came from the Wikipedia infobox are resolved
     through the article their infobox link points to, and dropped if that is not a person
     (the infobox also links countries, battles, ...); names still without an item are
     searched on Wikidata and accepted only if exactly one person with that name was alive
     (and at least 12) at the time of the battle
  2. fetch the commander items from Wikidata (description, birth/death, citizenship)
  3. fetch the lead section ("resume") of the commander and battle articles from Wikipedia
  4. group the battles by commander and write the documents
"""

import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from collect import (  # noqa: E402
    RAW_DIR, ROOT, WD_API, cache_read, cache_write, entity_ids, fetch_page, get_json, is_human,
    label, log, times, wd_get,
)
from geonames import fold  # noqa: E402
from scriptLocations import (  # noqa: E402
    WIKIS, battle_entry, battle_summaries, read_battles, summaries, wp_pages,
)

OUT = ROOT / "data" / "commanders.jsonl"

# Ranks and honorifics dropped before searching a name on Wikidata ("Tenente Brinc" -> "Brinc")
TITLES = re.compile(
    r"^(?:d\.|dom|dona|sir|general|gen\.|coronel|cel\.|major|tenente|capitão|almirante|marechal|"
    r"brigadeiro|comandante|conde|marquês|duque|visconde|barão)\s+",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# 1. Battles -> commander items
# --------------------------------------------------------------------------
def infobox_targets(battles):
    """(battle_id, link text) -> article title the battle's infobox link points to.
    battles.jsonl only keeps the link text, which is often not the title
    ("Arthur Wellesley" links to "Arthur Wellesley, 1.º Duque de Wellington")."""
    qids = {b["battle_id"] for b in battles if b["battle_id"].startswith("Q")}
    sites = wd_get(qids, "sitelinks")
    out = {}
    for b in battles:
        site = (sites.get(b["battle_id"]) or {}).get("sitelinks", {}).get("ptwiki")
        if not site:
            continue
        data = fetch_page(site["title"])  # same request and cache as collect.py
        if "parse" not in data:
            continue
        box = BeautifulSoup(data["parse"]["text"], "html.parser").select_one("table.infobox, table.infobox_v2")
        for a in box.find_all("a", href=True) if box else []:
            text = " ".join(a.get_text(" ", strip=True).split())
            href = a["href"]
            if href.startswith("/wiki/") and "new" not in a.get("class", []):
                title = unquote(href.removeprefix("/wiki/").split("#")[0]).replace("_", " ")
                out.setdefault((b["battle_id"], text), title)
    return out


def commanders_by_title(titles):
    """Article title -> Wikidata id, or None if the article is not about a person.
    Titles without an article are left out (those commanders stay keyed by name)."""
    pages = wp_pages("pt", titles)
    qids = {}
    for title in titles:
        props = pages.get(title, {}).get("pageprops", {})
        if "disambiguation" in props:
            qids[title] = None
        elif "wikibase_item" in props:
            qids[title] = props["wikibase_item"]
    entities = wd_get({q for q in qids.values() if q}, "claims|labels")
    return {t: q if q and is_human(entities.get(q, {})) else None for t, q in qids.items()}


def wd_search(name):
    """Wikidata items whose label or alias is exactly `name` (pt or en)."""
    found = []
    for lang in ("pt", "en"):
        key = hashlib.md5(f"{lang}|{name}".encode("utf-8")).hexdigest()
        cache = RAW_DIR / f"wds_{key}.json"
        data = cache_read(cache)
        if data is None:
            data = get_json(WD_API, {"action": "wbsearchentities", "search": name, "language": lang,
                                     "uselang": lang, "type": "item", "limit": 10, "format": "json"})
            if "search" in data:
                cache_write(cache, data)
            time.sleep(0.5)
        for r in data.get("search", []):
            if fold(r.get("match", {}).get("text", "")) == fold(name) and r["id"] not in found:
                found.append(r["id"])
    return found


def alive_at(person, year):
    """The person was at least 12 and alive in `year` (needs a birth or death date)."""
    born = [int(t[:4]) for t in times(person, "P569") if t[:4].isdigit()]
    died = [int(t[:4]) for t in times(person, "P570") if t[:4].isdigit()]
    if not born and not died:
        return False
    lo = born[0] + 12 if born else died[0] - 80
    hi = died[0] if died else born[0] + 90
    return lo <= year <= hi


def search_commanders(pairs):
    """{(battle, name)} -> Wikidata id, for the names that match exactly one person alive at the battle."""
    names = {TITLES.sub("", n).strip() for _, n in pairs}
    log(f"Searching {len(names)} names on Wikidata")
    hits = {n: wd_search(n) for n in names if len(n.split()) > 1}  # single words are too ambiguous
    people = wd_get({q for qs in hits.values() for q in qs}, "claims|labels")
    out = {}
    for b, n in pairs:
        year = int(b["date"][:4]) if b["date"] and b["date"][:4].isdigit() else None
        cands = [q for q in hits.get(TITLES.sub("", n).strip(), [])
                 if is_human(people.get(q, {})) and year and alive_at(people[q], year)]
        if len(cands) == 1:
            out[(b["battle_id"], n)] = cands[0]
    return out


def battle_commanders(battles):
    """battle_id -> list of (commander key, resolved_by); the key is the Wikidata id,
    or the name when it has none."""
    qids = {b["battle_id"] for b in battles if b["battle_id"].startswith("Q")}
    entities = wd_get(qids, "info|claims|labels")
    part_ids = {i for e in entities.values() for i in entity_ids(e, "P710")}
    log(f"Fetching {len(part_ids)} participants")
    participants = wd_get(part_ids, "claims|labels")

    # names that collect.py took from a human participant on Wikidata
    by_label = {}
    for b in battles:
        for i in entity_ids(entities.get(b["battle_id"]) or {}, "P710"):
            p = participants.get(i, {})
            if is_human(p) and label(p):
                by_label[(b["battle_id"], label(p))] = i

    # the rest came from the infobox links: resolve them through the article they point to
    from_infobox = [b for b in battles if any((b["battle_id"], c) not in by_label for c in b["commanders"])]
    log(f"Reading the infobox of {len(from_infobox)} battles")
    targets = infobox_targets(from_infobox)
    titles = {targets.get((b["battle_id"], c), c) for b in from_infobox for c in b["commanders"]}
    log(f"Looking up {len(titles)} infobox commanders on Wikipedia")
    by_title = commanders_by_title(titles)

    def infobox_key(b, c):
        return by_title.get(targets.get((b["battle_id"], c), c), c)  # None = the link was not a person

    # names with no Wikidata item yet: search them
    unresolved = {(b["battle_id"], c): b for b in battles for c in b["commanders"]
                  if (b["battle_id"], c) not in by_label and infobox_key(b, c) == c}
    by_search = search_commanders([(b, c) for (_, c), b in unresolved.items()])

    out = {}
    for b in battles:
        keys = []
        for c in b["commanders"]:
            pair = (b["battle_id"], c)
            if pair in by_label:
                key, how = by_label[pair], "wikidata participant"
            elif pair in by_search:
                key, how = by_search[pair], "wikidata search"
            else:
                key = infobox_key(b, c)
                how = "infobox link" if key and key != c else None
            if key and key not in [k for k, _ in keys]:
                keys.append((key, how))
        out[b["battle_id"]] = keys
    return out


# --------------------------------------------------------------------------
# 2-4. Commander documents
# --------------------------------------------------------------------------
def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    battles = read_battles()
    log(f"{len(battles)} battles")
    commanders_of = battle_commanders(battles)

    groups, resolved_by = defaultdict(list), {}
    for b in battles:
        for key, how in commanders_of[b["battle_id"]]:
            groups[key].append(b)
            resolved_by.setdefault(key, how)
    no_commanders = [b["name"] for b in battles if not commanders_of[b["battle_id"]]]

    qids = {k for k in groups if k.startswith("Q") and k[1:].isdigit()}
    log(f"Fetching {len(qids)} commander items")
    people = wd_get(qids, "info|claims|labels|descriptions|sitelinks")

    ref_ids = {i for e in people.values() for i in entity_ids(e, "P27")}
    log(f"Fetching {len(ref_ids)} linked items (citizenships)")
    ref = wd_get(ref_ids, "labels")

    person_summary = summaries(people)
    battle_summary = battle_summaries([b for bs in groups.values() for b in bs])

    records = []
    for key, bs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        e = people.get(key) or {}
        if "missing" in e:
            e = {}
        wp = person_summary.get(key, {})
        records.append(
            {
                "commander_id": key if e else "name_" + hashlib.md5(key.encode()).hexdigest()[:12],
                "name": label(e) or key,
                "resolved_by": resolved_by[key] if e else None,
                "description": next((e["descriptions"][l]["value"] for l in WIKIS if l in e.get("descriptions", {})), None),
                "birth_date": (times(e, "P569") or [None])[0],
                "death_date": (times(e, "P570") or [None])[0],
                "citizenship": [label(ref.get(i, {})) for i in entity_ids(e, "P27") if label(ref.get(i, {}))],
                "wikipedia_url": wp.get("url"),
                "summary": wp.get("summary"),
                "source": {
                    "wikipedia_revision": wp.get("revision"),
                    "wikidata_revision": e.get("lastrevid"),
                    "retrieved": wp.get("retrieved") or e.get("_retrieved"),
                },
                "battles": [battle_entry(b, battle_summary) for b in bs],
            }
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    log(f"\n{len(no_commanders)} battles without commanders")
    print(f"\nCommanders:            {len(records)}")
    print(f"With Wikidata id:      {sum(r['commander_id'].startswith('Q') for r in records)} "
          f"{dict(Counter(r['resolved_by'] for r in records if r['resolved_by']))}")
    print(f"With birth date:       {sum(bool(r['birth_date']) for r in records)}")
    print(f"With summary:          {sum(bool(r['summary']) for r in records)}")
    print(f"In more than 1 battle: {sum(len(r['battles']) > 1 for r in records)}")
    print(f"Battle links:          {sum(len(r['battles']) for r in records)}")
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
