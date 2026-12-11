"""
Schema operations shared by vector indexing and by battle indexing
"""

from pathlib import Path
import json

from pri_battles.solr_client import SolrClient
from pri_battles.config import SCHEMA_PATH

def apply_schema(
    client: SolrClient,
    schema_path: Path = SCHEMA_PATH,
    vector_dim: int | None =  None
) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    current = client.get(f"/schema")["schema"]

    types = {t["name"] for t in current["fieldTypes"]}
    fields = {f["name"] for f in current["fields"]}
    copies = {(c["source"], c["dest"]) for c in current.get("copyFields", [])}

    # Turn off schemaless mode: unknown fields must fail instead of being guessed
    client.post("config", {"set-user-property": {"update.autoCreateFields": "false"}})

    commands: dict[str, list] = {}
    for t in schema["add-field-type"]:
        if vector_dim is not None and t.get("class") == "solr.DenseVectorField":
            t["name"] = f"{t['name']}_{vector_dim}"
            t["vectorDimension"] = vector_dim
        commands.setdefault("replace-field-type" if t["name"] in types else "add-field-type", []).append(t)

    for f in schema["add-field"]:
        if vector_dim is not None and f["name"] == "vector":
            f["name"] = f"vector_{vector_dim}"
            f["type"] = f"{f['type']}_{vector_dim}"
        commands.setdefault("replace-field" if f["name"] in fields else "add-field", []).append(f)

    new_copies = [c for c in schema["add-copy-field"] if (c["source"], c["dest"]) not in copies]
    if new_copies:
        commands["add-copy-field"] = new_copies

    client.post("schema", commands)
    print(
        f"Schema: {len(schema['add-field-type'])} field types, {len(schema['add-field'])} fields, "
        f"{len(schema['add-copy-field'])} copy fields"
    )
