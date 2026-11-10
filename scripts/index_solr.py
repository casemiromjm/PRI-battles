"""Apply the schema and (re)index the battles in Solr (M2).

Safe to run several times: field types and fields are added the first time and replaced
afterwards, and the core is emptied before indexing.

Steps, all on the `battles` core (created by docker-compose.yaml):
  1. schema (solr/schema.json), with schemaless mode turned off;
  2. query-time synonyms (solr/synonyms_pt.txt) loaded into Solr's managed synonyms, then a
     core reload so they take effect;
  3. the two retrieval setups (solr/setups.json) stored as ParamSets, so a query only needs
     useParams=setup_a or useParams=setup_b;
  4. the documents (data/solr/battles.json, built by scripts/prepare_solr.py).

Usage: uv run scripts/index_solr.py [--url http://localhost:8983/solr] [--core battles]
"""

import argparse
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "solr" / "schema.json"
SYNONYMS = ROOT / "solr" / "synonyms_pt.txt"
SETUPS = ROOT / "solr" / "setups.json"
DOCS = ROOT / "data" / "solr" / "battles.json"
SYNONYMS_RESOURCE = "pt"  # the `managed` name used by the managedSynonymGraph filter in schema.json


def post(url, payload):
    r = requests.post(url, json=payload, timeout=60)
    if not r.ok:
        raise SystemExit(f"POST {url} failed ({r.status_code}):\n{r.text}")
    return r.json()


def apply_schema(core):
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
    print(f"Schema: {len(schema['add-field-type'])} field types, {len(schema['add-field'])} fields, "
          f"{len(schema['add-copy-field'])} copy fields")


def read_synonyms():
    """synonyms_pt.txt -> list of groups of equivalent terms."""
    groups = []
    for line in SYNONYMS.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            groups.append([t.strip().lower() for t in line.split(",") if t.strip()])
    return groups


def load_synonyms(core):
    """Replace the managed synonyms of the core with synonyms_pt.txt."""
    url = f"{core}/schema/analysis/synonyms/{SYNONYMS_RESOURCE}"
    current = requests.get(url, timeout=30).json()["synonymMappings"]["managedMap"]
    for term in current:  # start from an empty list, so removed lines don't stay behind
        requests.delete(f"{url}/{requests.utils.quote(term, safe='')}", timeout=30).raise_for_status()
    groups = read_synonyms()
    for group in groups:
        r = requests.put(url, json=group, timeout=30)  # a JSON list = all terms are equivalent
        if not r.ok:
            raise SystemExit(f"PUT {url} failed ({r.status_code}):\n{r.text}")
    print(f"Synonyms: {len(groups)} groups")


def reload_core(solr, name):
    """Managed synonyms only take effect after the core is reloaded."""
    r = requests.get(f"{solr}/admin/cores", params={"action": "RELOAD", "core": name}, timeout=120)
    if not r.ok:
        raise SystemExit(f"Reloading core {name} failed ({r.status_code}):\n{r.text}")


def store_setups(core):
    """Store setup_a / setup_b as ParamSets (keys starting with _ are comments)."""
    setups = json.loads(SETUPS.read_text(encoding="utf-8"))
    params = {name: {k: v for k, v in values.items() if not k.startswith("_")}
              for name, values in setups.items() if not name.startswith("_")}
    post(f"{core}/config/params", {"set": params})
    print(f"Setups: {', '.join(params)}")


def index(core):
    docs = json.loads(DOCS.read_text(encoding="utf-8"))
    post(f"{core}/update?commit=true", {"delete": {"query": "*:*"}})
    post(f"{core}/update?commit=true", docs)
    n = requests.get(f"{core}/select", params={"q": "*:*", "rows": 0}, timeout=30).json()["response"]["numFound"]
    print(f"Documents: {n} indexed (from {len(docs)} in {DOCS.relative_to(ROOT)})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8983/solr", help="Solr base URL")
    parser.add_argument("--core", default="battles")
    args = parser.parse_args()
    solr, name = args.url.rstrip("/"), args.core
    core = f"{solr}/{name}"
    try:
        status = requests.get(f"{solr}/admin/cores", params={"action": "STATUS"}, timeout=5).json()["status"]
    except requests.ConnectionError:
        raise SystemExit(f"Solr is not reachable at {solr}. Start it with: docker compose up -d")
    if name not in status:
        raise SystemExit(f"Core {name!r} does not exist. It is created by docker-compose.yaml: "
                         "docker compose up -d --force-recreate")

    apply_schema(core)
    load_synonyms(core)
    reload_core(solr, name)
    store_setups(core)
    index(core)


if __name__ == "__main__":
    main()
