"""Apply schema, managed synonyms, ParamSets, and (re)index battles in Solr.

Safe to run several times: field types and fields are added the first time and replaced
afterwards, and the core is emptied before indexing.
"""

import argparse
import json
from pathlib import Path

import requests

from pri_battles.config import (
    ROOT,
    SCHEMA_PATH,
    SETUPS_PATH,
    SOLR_CORE,
    SOLR_DOCS_PATH,
    SOLR_URL,
    SYNONYMS_PATH,
)
from pri_battles.solr_client import SolrClient

SYNONYMS_RESOURCE = "pt"  # matches `managed` name in solr/schema.json


def apply_schema(client: SolrClient, schema_path: Path = SCHEMA_PATH) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    current = requests.get(f"{client.core_url}/schema", timeout=30).json()["schema"]
    types = {t["name"] for t in current["fieldTypes"]}
    fields = {f["name"] for f in current["fields"]}
    copies = {(c["source"], c["dest"]) for c in current.get("copyFields", [])}

    # Turn off schemaless mode: unknown fields must fail instead of being guessed
    client.post("config", {"set-user-property": {"update.autoCreateFields": "false"}})

    commands: dict[str, list] = {}
    for t in schema["add-field-type"]:
        commands.setdefault("replace-field-type" if t["name"] in types else "add-field-type", []).append(t)
    for f in schema["add-field"]:
        commands.setdefault("replace-field" if f["name"] in fields else "add-field", []).append(f)
    new_copies = [c for c in schema["add-copy-field"] if (c["source"], c["dest"]) not in copies]
    if new_copies:
        commands["add-copy-field"] = new_copies

    client.post("schema", commands)
    print(
        f"Schema: {len(schema['add-field-type'])} field types, {len(schema['add-field'])} fields, "
        f"{len(schema['add-copy-field'])} copy fields"
    )


def read_synonyms(synonyms_path: Path = SYNONYMS_PATH) -> list[list[str]]:
    """synonyms_pt.txt -> list of groups of equivalent terms."""
    groups = []
    for line in synonyms_path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            groups.append([t.strip().lower() for t in line.split(",") if t.strip()])
    return groups


def load_synonyms(client: SolrClient, synonyms_path: Path = SYNONYMS_PATH) -> None:
    """Replace the managed synonyms of the core with synonyms_pt.txt."""
    url = f"{client.core_url}/schema/analysis/synonyms/{SYNONYMS_RESOURCE}"
    current = requests.get(url, timeout=30).json()["synonymMappings"]["managedMap"]
    for term in current:
        requests.delete(f"{url}/{requests.utils.quote(term, safe='')}", timeout=30).raise_for_status()
    groups = read_synonyms(synonyms_path)
    for group in groups:
        r = requests.put(url, json=group, timeout=30)
        if not r.ok:
            raise SystemExit(f"PUT {url} failed ({r.status_code}):\n{r.text}")
    print(f"Synonyms: {len(groups)} groups")


def store_setups(client: SolrClient, setups_path: Path = SETUPS_PATH) -> None:
    """Store retrieval setups as Solr ParamSets (keys starting with _ are comments)."""
    setups = json.loads(setups_path.read_text(encoding="utf-8"))
    params = {
        name: {k: v for k, v in values.items() if not k.startswith("_")}
        for name, values in setups.items()
        if not name.startswith("_")
    }
    client.post("config/params", {"set": params})
    print(f"Setups: {', '.join(params)}")


def index_documents(client: SolrClient, docs_path: Path = SOLR_DOCS_PATH) -> None:
    docs = json.loads(docs_path.read_text(encoding="utf-8"))
    client.post("update?commit=true", {"delete": {"query": "*:*"}})
    client.post("update?commit=true", docs)
    resp = client.select({"q": "*:*", "rows": 0})
    print(f"Documents: {resp['numFound']} indexed (from {len(docs)} in {docs_path.relative_to(ROOT)})")


def run_indexing(base_url: str = SOLR_URL, core: str = SOLR_CORE) -> None:
    client = SolrClient(base_url=base_url, core=core)
    try:
        status = requests.get(
            f"{client.base_url}/admin/cores", params={"action": "STATUS"}, timeout=5
        ).json()["status"]
    except requests.ConnectionError:
        raise SystemExit(f"Solr is not reachable at {client.base_url}. Start it with: docker compose up -d")
    if client.core not in status:
        raise SystemExit(
            f"Core {client.core!r} does not exist. It is created by docker-compose.yaml: "
            "docker compose up -d --force-recreate"
        )

    apply_schema(client)
    load_synonyms(client)
    client.reload()
    store_setups(client)
    index_documents(client)


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply schema, synonyms, ParamSets, and index documents in Solr.")
    parser.add_argument("--url", default=SOLR_URL, help="Solr base URL")
    parser.add_argument("--core", default=SOLR_CORE, help="Solr core name")
    args = parser.parse_args()
    run_indexing(base_url=args.url, core=args.core)
