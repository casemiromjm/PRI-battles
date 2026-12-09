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
    SOLR_BATTLES_CORE,
    SOLR_DOCS_PATH,
    SOLR_URL,
    SYNONYMS_PATH, DEFAULT_MODEL, SOLR_CHUNKS_CORE, DEFAULT_MAX_WORDS, DEFAULT_OVERLAP_WORDS, EMBEDDINGS_DIR, CHUNKS_SCHEMA_PATH,
)
from pri_battles.solr_client import SolrClient

SYNONYMS_RESOURCE = "pt"  # matches `managed` name in solr/schema.json

def _ensure_core(client: SolrClient):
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

def run_indexing(base_url: str = SOLR_URL, core: str = SOLR_BATTLES_CORE) -> None:
    client = SolrClient(base_url=base_url, core=core)
    _ensure_core(client)

    apply_schema(client)
    load_synonyms(client)
    client.reload()
    store_setups(client)
    index_documents(client)

def index_chunks(client: SolrClient, chunks_path: Path, batch_size: int = 200) -> None:
    if not chunks_path.exists():
        raise SystemExit(
            f"Embeddings cache not found: {chunks_path.relative_to(ROOT)}\n"
            "Run `just embed` (or `uv run --no-sync scripts/build_embeddings.py`) first."
        )

    with open(chunks_path, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]

    client.post("update?commit=true", {"delete": {"query": "*:*"}})
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        # commit when there is no more embeddings in chunks
        commit = "true" if start + batch_size >= len(chunks) else "false"
        client.post(f"update?commit={commit}", batch)

    resp = client.select({
        "q": "*:*",
        "rows": 0
    })
    print(f"Chunks: {resp['numFound']} indexed from ({len(chunks)}) in {chunks_path.relative_to(ROOT)}")

def run_chunk_indexing(
    base_url: str = SOLR_URL,
    core: str = SOLR_CHUNKS_CORE,
    model: str = DEFAULT_MODEL,
    max_words: int = DEFAULT_MAX_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
    chunks_path: Path | None = None
):
    if chunks_path is None:
        slug = model.replace("/", "__").replace(" ", "_")
        chunks_path = EMBEDDINGS_DIR / f"{slug}_mw{max_words}_ow{overlap_words}.jsonl"

    client = SolrClient(base_url=base_url, core=core)
    _ensure_core(client)

    apply_schema(client, schema_path=CHUNKS_SCHEMA_PATH)
    index_chunks(client, chunks_path=chunks_path)

def main() -> None:
    parser = argparse.ArgumentParser(description="Apply schema, synonyms, ParamSets, and index documents in Solr.")

    parser.add_argument("--url", default=SOLR_URL, help="Solr base URL")
    parser.add_argument("--core", default=None, help="Solr core name")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Embeddings model name (use with --chunks)")
    parser.add_argument("--chunks", action="store_true", help="Index cached chunk embeddings into battle_chunks core")

    args = parser.parse_args()

    if args.chunks:
        run_chunk_indexing(base_url=args.url, core=args.core or SOLR_CHUNKS_CORE, model=args.model)
    else:
        run_indexing(base_url=args.url, core=args.core or SOLR_BATTLES_CORE)
