"""Build the Solr documents (M2) from the M1 collection.

The three M1 files keep being three kinds of documents, told apart by `doc_type`:

  battles.jsonl    -> data/solr/battles.json     (doc_type = battle)
  locations.jsonl  -> data/solr/locations.json   (doc_type = location)
  commanders.jsonl -> data/solr/commanders.json  (doc_type = commander)

Every document has the same core fields (id, doc_type, name, text, wikipedia_url), so the
same query can run over any of them. The links between them are kept as ids
(battle.location_id, battle.commander_ids, location/commander.battle_ids).

Battles are also enriched with the location and commander data they need for searching
(region, present-day country, commander names), because Solr has no joins at ranking time.

Each output file is a JSON array, ready to POST to /solr/<core>/update.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "solr"


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def parse_years(date):
    """'1015-07/1016-04' -> (1015, 1016); '1071-01-18' -> (1071, 1071); None -> (None, None)."""
    if not date:
        return None, None
    years = []
    for part in date.split("/"):
        m = re.match(r"^(-?\d{1,4})", part.strip())
        if m:
            years.append(int(m.group(1)))
    if not years:
        return None, None
    return years[0], years[-1]


def unique(values):
    """Remove empty values and case-insensitive duplicates, keeping order."""
    seen, out = set(), []
    for v in values:
        if v and v.strip().lower() not in seen:
            seen.add(v.strip().lower())
            out.append(v.strip())
    return out


def coords_str(coords):
    return f"{coords[0]},{coords[1]}" if coords else None


def clean(doc):
    """Solr rejects nulls/empty lists in typed fields: drop them."""
    return {k: v for k, v in doc.items() if v not in (None, [], "")}


def battle_doc(b, loc, cmds):
    year_start, year_end = parse_years(b["date"])
    geonames = (loc or {}).get("geonames") or {}
    return clean({
        "id": b["battle_id"],
        "doc_type": "battle",
        "name": b["name"],
        "text": b["unstructured_text"],
        "wikipedia_url": b["source"]["wikipedia_url"],
        "country": b["country"],
        "date": b["date"],
        "date_text": b["date_text"],
        "year_start": year_start,
        "year_end": year_end,
        # location (from battles.jsonl + locations.jsonl)
        "location_id": loc and loc["location_id"],
        "location_name": b["location"]["name"],
        "location_coords": coords_str(b["location"]["coordinates"] or (loc and loc.get("coordinates"))),
        "location_description": loc and loc.get("description"),
        "location_region": geonames.get("admin1"),
        "location_country": loc and loc.get("present_country"),
        # commanders (from battles.jsonl + commanders.jsonl)
        "commander_ids": [c["commander_id"] for c in cmds],
        "commanders": unique(b["commanders"] + [c["name"] for c in cmds]),
        "commander_descriptions": unique(c.get("description") for c in cmds),
    })


def location_doc(loc):
    geonames = loc.get("geonames") or {}
    return clean({
        "id": loc["location_id"],
        "doc_type": "location",
        "name": loc["name"],
        "text": loc["summary"],
        "wikipedia_url": loc["wikipedia_url"],
        "description": loc["description"],
        "location_level": loc["level"],
        "location_type": loc["type"],
        "historical_country": loc["country"],
        "location_country": loc["present_country"],
        "country_code": loc["country_code"],
        "location_region": geonames.get("admin1"),
        "population": geonames.get("population"),
        "location_coords": coords_str(loc["coordinates"]),
        "battle_ids": [b["battle_id"] for b in loc["battles"]],
        "battles": [b["name"] for b in loc["battles"]],
    })


def commander_doc(c):
    birth_year, _ = parse_years(c["birth_date"])
    death_year, _ = parse_years(c["death_date"])
    return clean({
        "id": c["commander_id"],
        "doc_type": "commander",
        "name": c["name"],
        "text": c["summary"],
        "wikipedia_url": c["wikipedia_url"],
        "description": c["description"],
        "birth_date": c["birth_date"],
        "death_date": c["death_date"],
        "birth_year": birth_year,
        "death_year": death_year,
        "citizenship": c["citizenship"],
        "battle_ids": [b["battle_id"] for b in c["battles"]],
        "battles": [b["name"] for b in c["battles"]],
    })


def write(name, docs):
    path = OUT / f"{name}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(docs, f, ensure_ascii=False, indent=1)
    print(f"Wrote {len(docs):4} documents to {path.relative_to(ROOT)}")


def coverage(docs, fields):
    for field in fields:
        print(f"    {field:18} {sum(1 for d in docs if field in d):4}/{len(docs)}")


def main():
    battles = read_jsonl(DATA / "battles.jsonl")
    locations = read_jsonl(DATA / "locations.jsonl")
    commanders = read_jsonl(DATA / "commanders.jsonl")

    # battle_id -> location / list of commanders (the links are stored on the location/commander side)
    location_of = {b["battle_id"]: loc for loc in locations for b in loc["battles"]}
    commanders_of = {}
    for c in commanders:
        for b in c["battles"]:
            commanders_of.setdefault(b["battle_id"], []).append(c)

    battle_docs = [battle_doc(b, location_of.get(b["battle_id"]), commanders_of.get(b["battle_id"], []))
                   for b in battles]
    location_docs = [location_doc(loc) for loc in locations]
    commander_docs = [commander_doc(c) for c in commanders]

    OUT.mkdir(parents=True, exist_ok=True)
    write("battles", battle_docs)
    coverage(battle_docs, ("text", "year_start", "location_region", "location_country", "commanders"))
    write("locations", location_docs)
    coverage(location_docs, ("text", "location_region", "location_country", "location_coords"))
    write("commanders", commander_docs)
    coverage(commander_docs, ("text", "description", "birth_year", "citizenship"))


if __name__ == "__main__":
    main()
