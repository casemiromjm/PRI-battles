"""Build a locations collection from the "location" field of data/battles.jsonl.

Usage:   uv run scripts/scrapers/scriptLocations.py      (run scripts/collect.py first)
Output:  data/locations.jsonl   one JSON document per location:
             {location_id, name, level, description, type, country, present_country, country_code,
              coordinates, geonames{...}, wikipedia_url, summary,
              source{wikipedia_revision, wikidata_revision, retrieved},
              battles: [{battle_id, name, date, summary}]}

level:            "country" when the location is a whole country (the battle only has a country
                  on Wikidata, e.g. "Brasil"), else "place"
country:          the country Wikidata gives for the location (P17); can be a former state
                  ("Império Português")
present_country / country_code:  the present-day country (ISO 3166 code), from GeoNames
geonames:         the GeoNames place linked to the location (see scripts/geonames.py)

Pipeline:
  1. read the battles and find the Wikidata item of each battle's location
     (P276 "location", else P17 "country" - the same rule collect.py uses for location.name);
     battles whose item has neither are matched by looking up the location name on Wikipedia
  2. fetch the location items from Wikidata (description, type, country, coordinates)
  3. link each location to GeoNames (present-day country, region, population)
  4. fetch the lead section ("resume") of the location and battle articles from Wikipedia
  5. group the battles by location and write the documents
"""

import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from collect import (  # noqa: E402
    RAW_DIR, ROOT, cache_read, cache_write, claim_values, coordinates, entity_ids, get_json,
    label, log, retrieved, wd_get,
)
from geonames import GeoNames  # noqa: E402

BATTLES = ROOT / "data" / "battles.jsonl"
OUT = ROOT / "data" / "locations.jsonl"

# Wikipedias to take the summaries from, in order of preference
WIKIS = ("pt", "en")


# --------------------------------------------------------------------------
# Wikipedia helpers
# --------------------------------------------------------------------------
def wp_query(lang, titles):
    """Lead section, Wikidata id and URL of up to 20 titles (TextExtracts' exintro limit)."""
    key = hashlib.md5((lang + "|".join(titles)).encode("utf-8")).hexdigest()
    cache = RAW_DIR / f"wpq_{key}.json"
    data = cache_read(cache)
    if data is not None:
        return {**data, "_retrieved": retrieved(data, cache)}
    data = get_json(
        f"https://{lang}.wikipedia.org/w/api.php",
        {
            "action": "query",
            "titles": "|".join(titles),
            "prop": "extracts|pageprops|info",
            "exintro": 1,
            "explaintext": 1,
            "exlimit": 20,
            "ppprop": "wikibase_item|disambiguation",
            "inprop": "url",
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        },
    )
    if "query" in data:
        cache_write(cache, data)
    time.sleep(0.1)
    return data


def wp_pages(lang, titles):
    """requested title -> page dict (only existing pages), following normalization/redirects."""
    titles, out = sorted(set(titles)), {}
    for i in range(0, len(titles), 20):
        batch = titles[i : i + 20]
        data = wp_query(lang, batch)
        q = data.get("query", {})
        alias = {t: t for t in batch}
        for step in ("normalized", "redirects"):
            for m in q.get(step, []):
                for t, cur in alias.items():
                    if cur == m["from"]:
                        alias[t] = m["to"]
        pages = {p["title"]: {**p, "_retrieved": data.get("_retrieved")} for p in q.get("pages", []) if not p.get("missing")}
        for t, final in alias.items():
            if final in pages:
                out[t] = pages[final]
    return out


def lead(page):
    """Lead section as plain text, paragraphs separated by blank lines."""
    text = (page or {}).get("extract") or ""
    return "\n\n".join(p.strip() for p in text.split("\n") if p.strip()) or None


def current_ids(entity, pid):
    """Like entity_ids, but the preferred statement (or one without an end date) first,
    e.g. the current country of a place rather than a historical one."""
    def rank(c):
        if c.get("rank") == "preferred":
            return 0
        return 2 if "P582" in c.get("qualifiers", {}) else 1
    claims = sorted(entity.get("claims", {}).get(pid, []), key=rank)
    return [
        c["mainsnak"]["datavalue"]["value"]["id"]
        for c in claims
        if c.get("rank") != "deprecated" and c["mainsnak"].get("snaktype") == "value"
    ]


def clean_name(name):
    """'Guidaje , Guiné .' -> 'Guidaje, Guiné' (the infobox text has spaces before punctuation)."""
    return re.sub(r"\s+([,.;)])", r"\1", name or "").strip(" .") or None


def first_paragraph(text):
    return next((p for p in (text or "").split("\n\n") if p.strip()), None)


def summaries(entities):
    """qid -> {summary, url, revision, retrieved} from the first wiki in WIKIS where the item has an article."""
    out = {}
    for lang in WIKIS:
        wanted = {}
        for qid, e in entities.items():
            site = e.get("sitelinks", {}).get(f"{lang}wiki")
            if qid not in out and site:
                wanted[site["title"]] = qid
        log(f"Fetching {len(wanted)} {lang}.wikipedia summaries")
        for title, page in wp_pages(lang, wanted).items():
            if lead(page):
                out[wanted[title]] = {"summary": lead(page), "url": page.get("fullurl"),
                                      "revision": page.get("lastrevid"), "retrieved": page["_retrieved"]}
    return out


def battle_summaries(battles):
    """battle_id -> lead section of its article (else the first paragraph of unstructured_text)."""
    qids = {b["battle_id"] for b in battles if b["battle_id"].startswith("Q")}
    log(f"Fetching sitelinks of {len(qids)} battles")
    found = summaries(wd_get(qids, "sitelinks"))
    return {
        b["battle_id"]: found.get(b["battle_id"], {}).get("summary") or first_paragraph(b["unstructured_text"])
        for b in battles
    }


def battle_entry(b, summary_of):
    return {"battle_id": b["battle_id"], "name": b["name"], "date": b["date"], "summary": summary_of[b["battle_id"]]}


# --------------------------------------------------------------------------
# 1. Battles -> location items
# --------------------------------------------------------------------------
def read_battles():
    with BATTLES.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def location_by_name(names):
    """Location name -> Wikidata id, looking the name (or its first comma part) up on pt.wikipedia."""
    candidates = {n: [n, n.split(",")[0].strip()] for n in names}
    pages = wp_pages("pt", [c for cs in candidates.values() for c in cs])
    out = {}
    for name, cs in candidates.items():
        for c in cs:
            props = pages.get(c, {}).get("pageprops", {})
            if "wikibase_item" in props and "disambiguation" not in props:
                out[name] = props["wikibase_item"]
                break
    return out


def battle_locations(battles):
    """battle_id -> location qid (or None)."""
    qids = {b["battle_id"] for b in battles if b["battle_id"].startswith("Q")}
    entities = wd_get(qids, "info|claims|labels")  # same request as collect.py, so it is cached

    loc = {}
    for b in battles:
        e = entities.get(b["battle_id"]) or {}
        ids = entity_ids(e, "P276") or entity_ids(e, "P17")
        loc[b["battle_id"]] = ids[0] if ids else None

    unresolved = {clean_name(b["location"]["name"]) for b in battles if not loc[b["battle_id"]]} - {None}
    if unresolved:
        log(f"Looking up {len(unresolved)} location names on Wikipedia")
        by_name = location_by_name(unresolved)
        for b in battles:
            if not loc[b["battle_id"]]:
                loc[b["battle_id"]] = by_name.get(clean_name(b["location"]["name"]))
    return loc


def link_geonames(gn, e, name, wd_code=None):
    """(level, country_code, geonames record) of a location (Wikidata entity e, may be {}).
    wd_code: ISO code of its Wikidata country if that is a present-day state. It is preferred
    over GeoNames, whose closest town can be across a border (Humaitá, on the Paraguay river);
    GeoNames gives the country when Wikidata's is a former state (Ceuta: Califado Almóada)."""
    iso = next((v for v in claim_values(e, "P297") if isinstance(v, str)), None)
    if iso or (not e and gn.country_code(name)):  # the location is a whole country
        code = iso or gn.country_code(name)
        return "country", code, gn.country_record(code)

    place = next((gn.by_geonames_id(v) for v in claim_values(e, "P1566") if gn.by_geonames_id(v)), None)
    coords = coordinates(e)
    if not place and coords:
        place = gn.nearest(*coords, wd_code)
    # free text ("Sapucai, Paraguai"): a part that is a country gives the country,
    # the first part that is a place name gives the place
    parts = [p.strip(" ()") for p in re.split(r",|\(|\)| e ", name) if p.strip(" ()")]
    hint = next((gn.country_code(p) for p in reversed(parts) if gn.country_code(p)), None)
    if not place and not coords:
        place = next((m for p in parts for m in [gn.by_place_name(p, hint) or gn.by_place_name(p)] if m), None)
    return "place", wd_code or (place or {}).get("country_code") or hint, place


# --------------------------------------------------------------------------
# 2-5. Location documents
# --------------------------------------------------------------------------
def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    battles = read_battles()
    log(f"{len(battles)} battles")
    loc_of = battle_locations(battles)

    # group the battles; locations without a Wikidata item are keyed by name
    groups = defaultdict(list)
    no_location = []
    for b in battles:
        key = loc_of[b["battle_id"]] or clean_name(b["location"]["name"])
        if key:
            groups[key].append(b)
        else:
            no_location.append(b["name"])

    loc_qids = {k for k in groups if k.startswith("Q") and k[1:].isdigit()}
    log(f"Fetching {len(loc_qids)} location items")
    locs = wd_get(loc_qids, "info|claims|labels|descriptions|sitelinks")

    ref_ids = {i for e in locs.values() for pid in ("P31", "P17") for i in entity_ids(e, pid)}
    log(f"Fetching {len(ref_ids)} linked items (types, countries)")
    ref = wd_get(ref_ids, "claims|labels")

    def wd_country_code(e):
        """ISO code of the location's Wikidata country, if it is a present-day state."""
        for i in current_ids(e, "P17"):
            c = ref.get(i, {})
            if not claim_values(c, "P576"):  # no dissolution date
                return next((v for v in claim_values(c, "P297") if isinstance(v, str)), None)
        return None

    gn = GeoNames()
    loc_summary = summaries(locs)
    battle_summary = battle_summaries([b for bs in groups.values() for b in bs])

    records = []
    for key, bs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        e = locs.get(key) or {}
        if "missing" in e:
            e = {}
        wp = loc_summary.get(key, {})
        level, code, place = link_geonames(gn, e, label(e) or key, wd_country_code(e))
        records.append(
            {
                "location_id": key if e else "name_" + hashlib.md5(key.encode()).hexdigest()[:12],
                "name": label(e) or key,
                "level": level,
                "description": next((e["descriptions"][l]["value"] for l in WIKIS if l in e.get("descriptions", {})), None),
                "type": [label(ref.get(i, {})) for i in entity_ids(e, "P31") if label(ref.get(i, {}))],
                "country": next((label(ref.get(i, {})) for i in current_ids(e, "P17") if label(ref.get(i, {}))), None),
                "present_country": gn.country_name(code) if code else None,
                "country_code": code,
                "coordinates": coordinates(e),
                "geonames": place,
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

    if no_location:
        log(f"\n{len(no_location)} battles without a location: {', '.join(no_location)}")
    print(f"\nLocations:             {len(records)}")
    print(f"With Wikidata id:      {sum(r['location_id'].startswith('Q') for r in records)}")
    print(f"With coordinates:      {sum(bool(r['coordinates']) for r in records)}")
    print(f"With summary:          {sum(bool(r['summary']) for r in records)}")
    print(f"Whole countries:       {sum(r['level'] == 'country' for r in records)}")
    print(f"Present-day country:   {sum(bool(r['country_code']) for r in records)}")
    print(f"Linked to GeoNames:    {sum(bool(r['geonames']) for r in records)} "
          f"{dict(Counter(r['geonames']['match'] for r in records if r['geonames']))}")
    print(f"Battles assigned:      {sum(len(r['battles']) for r in records)}")
    print(f"Battle summaries:      {sum(bool(b['summary']) for r in records for b in r['battles'])}")
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
