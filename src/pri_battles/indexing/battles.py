"""
Indexing our main documents (battles!). Lexical core.
"""

from pathlib import Path
from urllib.parse import quote
import json

from pri_battles.solr_client import SolrClient
from pri_battles.config import SYNONYMS_PATH, SETUPS_PATH, ROOT, SOLR_DOCS_PATH, SOLR_URL, SOLR_BATTLES_CORE
from pri_battles.indexing.schema import apply_schema

SYNONYMS_RESOURCE = "pt"  # matches `managed` name in solr/schema.json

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
    url_path_synonym = f"/schema/analysis/synonyms/{SYNONYMS_RESOURCE}"

    current = client.get(url_path_synonym)["synonymMappings"]["managedMap"]
    for term in current:
        client.delete(f"{url_path_synonym}/{quote(term, safe='')}")

    groups = read_synonyms(synonyms_path)
    for group in groups:
        client.put(f"{url_path_synonym}", group)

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

def _index_documents(client: SolrClient, docs_path: Path = SOLR_DOCS_PATH) -> None:
    docs = json.loads(docs_path.read_text(encoding="utf-8"))

    n = client.replace_docs(docs)

    print(f"Documents: {n} indexed (from {len(docs)} in {docs_path.relative_to(ROOT)})")

def run_indexing(base_url: str = SOLR_URL, core: str = SOLR_BATTLES_CORE) -> None:
    client = SolrClient(base_url=base_url, core=core)
    client.ensure_core()

    apply_schema(client)
    load_synonyms(client)
    client.reload()
    store_setups(client)
    _index_documents(client)
