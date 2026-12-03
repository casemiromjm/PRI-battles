"""Build the Solr documents from the M1 JSONL collection.

The retrieval unit is the battle: one Solr document per battle. Locations and commanders
enrich the battle they belong to:
  - locations.jsonl  -> location description, region (GeoNames admin1), present-day country
  - commanders.jsonl -> commander names (resolved via Wikidata) and their descriptions

Input:  data/battles.jsonl, data/locations.jsonl, data/commanders.jsonl
Output: data/solr/battles.json
"""

import json
import re
from pathlib import Path
from typing import Any

from pri_battles.config import DATA_DIR, ROOT, SOLR_DOCS_PATH


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def parse_years(date: str | None) -> tuple[int | None, int | None]:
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


def unique(values) -> list[str]:
    """Remove empty values and case-insensitive duplicates, keeping order."""
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        if v and v.strip().lower() not in seen:
            seen.add(v.strip().lower())
            out.append(v.strip())
    return out


def battle_doc(b: dict[str, Any], loc: dict[str, Any] | None, cmds: list[dict[str, Any]]) -> dict[str, Any]:
    year_start, year_end = parse_years(b["date"])
    geonames = (loc or {}).get("geonames") or {}
    coords = b["location"]["coordinates"] or (loc and loc.get("coordinates"))
    doc = {
        "id": b["battle_id"],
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
        "location_coords": f"{coords[0]},{coords[1]}" if coords else None,
        "location_description": loc and loc.get("description"),
        "location_region": geonames.get("admin1"),
        "location_country": loc and loc.get("present_country"),
        # commanders (from battles.jsonl + commanders.jsonl)
        "commander_ids": [c["commander_id"] for c in cmds],
        "commanders": unique(b["commanders"] + [c["name"] for c in cmds]),
        "commander_descriptions": unique(c.get("description") for c in cmds),
    }
    # Solr rejects nulls/empty lists in typed fields: drop them
    return {k: v for k, v in doc.items() if v not in (None, [], "")}


def build_solr_docs(data_dir: Path = DATA_DIR, out_path: Path = SOLR_DOCS_PATH) -> list[dict[str, Any]]:
    battles = read_jsonl(data_dir / "battles.jsonl")
    locations = read_jsonl(data_dir / "locations.jsonl")
    commanders = read_jsonl(data_dir / "commanders.jsonl")

    location_of = {b["battle_id"]: loc for loc in locations for b in loc["battles"]}
    commanders_of: dict[str, list[dict[str, Any]]] = {}
    for c in commanders:
        for b in c["battles"]:
            commanders_of.setdefault(b["battle_id"], []).append(c)

    docs = [
        battle_doc(b, location_of.get(b["battle_id"]), commanders_of.get(b["battle_id"], []))
        for b in battles
    ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(docs, f, ensure_ascii=False, indent=1)

    print(f"Wrote {len(docs)} documents to {out_path.relative_to(ROOT)}")
    for field in ("year_start", "location_coords", "location_region", "location_country", "commanders"):
        print(f"  {field:18} {sum(1 for d in docs if field in d):4}/{len(docs)}")
    return docs


def main() -> None:
    build_solr_docs()
