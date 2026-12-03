"""M3 placeholder: compute and cache dense embeddings for battles.

Keeping embedding generation separate from Solr indexing lets you cache vectors under
`data/embeddings/<model_slug>.json` (gitignored) so re-indexing or tweaking lexical
ParamSets does not require re-encoding all 238 battles.
"""

from pathlib import Path

from pri_battles.config import EMBEDDINGS_DIR


def embedding_cache_path(model_name: str, embeddings_dir: Path = EMBEDDINGS_DIR) -> Path:
    slug = model_name.replace("/", "__").replace(" ", "_")
    return embeddings_dir / f"{slug}.json"
