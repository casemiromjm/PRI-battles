"""Apply the schema and (re)index battles, locations and commanders in Solr (M2).

Safe to run several times: field types and fields are added the first time and replaced
afterwards, and each core is emptied before indexing.

Each document type has its own core, so that term statistics (IDF) of one type don't affect
the ranking of another:
  data/solr/battles.json    -> core `battles`
  data/solr/locations.json  -> core `locations`
  data/solr/commanders.json -> core `commanders`
The cores are created by docker-compose.yaml. All use the same schema (solr/schema.json);
fields a type doesn't have simply stay empty. Cross-core links (battle_ids, location_id,
commander_ids) can be followed with {!join fromIndex=<core> from=... to=...}.

Requires Solr running (docker compose up -d) and data/solr/{battles,locations,commanders}.json
(built by scripts/prepare_solr.py).

Usage: uv run scripts/index_solr.py [--url http://localhost:8983/solr]
"""

import argparse
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "solr" / "schema.json"
DOCS_DIR = ROOT / "data" / "solr"
CORES = ("battles", "locations", "commanders")  # also the names of the files in DOCS_DIR


def post(url, payload):
    r = requests.post(url, json=payload, timeout=60)
    if not r.ok:
        raise SystemExit(f"POST {url} failed ({r.status_code}):\n{r.text}")
    return r.json()


def apply_schema(core):
    """Apply solr/schema.json to one core."""
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    current = requests.get(f"{core}/schema", timeout=30).json()["schema"]
    types = {t["name"] for t in current["fieldTypes"]}
    fields = {f["name"] for f in current["fields"]}
    copies = {(c["source"], c["dest"]) for c in current.get("copyFields", [])}

    # Turn off schemaless mode: unknown fields must fail instead of being guessed
    post(f"{core}/config", {"set-user-property": {"update.autoCreateFields": "false"}})

    # schema.json is in Schema API format (add-*), so it can also be POSTed with curl on an
    # empty core. Here, anything that already exists is replaced instead of added.
    commands = {}
    for t in schema["add-field-type"]:
        commands.setdefault("replace-field-type" if t["name"] in types else "add-field-type", []).append(t)
    for f in schema["add-field"]:
        commands.setdefault("replace-field" if f["name"] in fields else "add-field", []).append(f)
    new_copies = [c for c in schema["add-copy-field"] if (c["source"], c["dest"]) not in copies]
    if new_copies:
        commands["add-copy-field"] = new_copies

    post(f"{core}/schema", commands)
    return len(schema["add-field-type"]), len(schema["add-field"]), len(schema["add-copy-field"])


def index(core, path):
    """Empty one core and index the JSON array in `path` into it. Returns the number of docs."""
    docs = json.loads(path.read_text(encoding="utf-8"))
    post(f"{core}/update?commit=true", {"delete": {"query": "*:*"}})
    post(f"{core}/update?commit=true", docs)
    return requests.get(f"{core}/select", params={"q": "*:*", "rows": 0}, timeout=30).json()["response"]["numFound"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8983/solr", help="Solr base URL")
    solr = parser.parse_args().url.rstrip("/")
    try:
        status = requests.get(f"{solr}/admin/cores", params={"action": "STATUS"}, timeout=5).json()["status"]
    except requests.ConnectionError:
        raise SystemExit(f"Solr is not reachable at {solr}. Start it with: docker compose up -d")
    missing = [c for c in CORES if c not in status]
    if missing:
        raise SystemExit(f"Missing cores {missing}. They are created by docker-compose.yaml: "
                         "docker compose up -d --force-recreate")

    for name in CORES:
        core = f"{solr}/{name}"
        n_types, n_fields, n_copies = apply_schema(core)
        n = index(core, DOCS_DIR / f"{name}.json")
        print(f"{name:10} schema ({n_types} types, {n_fields} fields, {n_copies} copy fields), {n:4} documents indexed")


if __name__ == "__main__":
    main()
