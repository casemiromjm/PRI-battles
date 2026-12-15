"""
Indexing vectors.
"""

from pathlib import Path
import json

from pri_battles.solr_client import SolrClient
from pri_battles.config import ROOT, SOLR_URL, SOLR_CHUNKS_CORE, DEFAULT_MODEL, DEFAULT_MAX_WORDS, DEFAULT_OVERLAP_WORDS, EMBEDDINGS_DIR, CHUNKS_SCHEMA_PATH
from pri_battles.indexing.schema import apply_schema
from pri_battles.indexing.embeddings import get_embedding_cache_path

def _load_chunks_embeddings_from_cache(chunks_path: Path) -> list[dict]:
    if not chunks_path.exists():
        raise SystemExit(
            f"Embeddings cache not found: {chunks_path.relative_to(ROOT)}\n"
            "Run `just embed` (or `uv run --no-sync scripts/build_embeddings.py`) first."
        )

    with open(chunks_path, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]

    if not chunks:
        raise SystemExit(f"Embeddings cache is empty: {chunks_path.relative_to(ROOT)}")

    return chunks

def run_chunk_indexing(
    base_url: str = SOLR_URL,
    core: str = SOLR_CHUNKS_CORE,
    model: str = DEFAULT_MODEL,
    max_words: int = DEFAULT_MAX_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
    chunks_path: Path | None = None,
    batch_size: int = 200,
):
    if chunks_path is None:
        chunks_path = get_embedding_cache_path(model, max_words=max_words, overlap_word=overlap_words)

    chunks = _load_chunks_embeddings_from_cache(chunks_path=chunks_path)
    dim = len(chunks[0]["vector"])

    # workaround for lucene: to have multiple vectors with different sizes
    field = f"vector_{dim}"
    for c in chunks:
        c[field] = c.pop("vector")

    client = SolrClient(base_url=base_url, core=core)
    client.ensure_core()

    apply_schema(client, schema_path=CHUNKS_SCHEMA_PATH, vector_dim=dim)

    n = client.replace_docs(chunks, batch_size=batch_size)
    print(f"Chunks: {n} indexed from ({len(chunks)}) in {chunks_path.relative_to(ROOT)}")
