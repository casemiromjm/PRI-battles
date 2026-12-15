"""Pick the passages of each candidate battle that best match the query.

Battle articles have up to ~15k words, so a re-ranker cannot read 20 of them in full. It reads
the chunks closest to the query instead, taken from the same core used by semantic search.
"""

from typing import Any
from sentence_transformers import SentenceTransformer

from pri_battles.config import DEFAULT_MODEL, SOLR_CHUNKS_CORE
from pri_battles.indexing.embeddings import query_prefix
from pri_battles.solr_client import SolrClient

# Above the number of chunks in the core: every chunk of the candidates is scored (exact search)
ALL_CHUNKS = 10_000

class PassageSelector:
    def __init__(self, model_name: str = DEFAULT_MODEL, client: SolrClient | None = None):
        self.model_name = model_name
        self.client = client or SolrClient(core=SOLR_CHUNKS_CORE)
        # on the CPU: it only encodes one short query, and the GPU memory is needed by the LLM
        self.model = SentenceTransformer(model_name, device="cpu")

    def select(self, query: str, battle_ids: list[str], per_battle: int = 1) -> dict[str, str]:
        """battle_id -> its `per_battle` best passages, joined in document order."""
        if not battle_ids:
            return {}

        prefixed_query = f"{query_prefix(self.model_name)}{query}"
        vec = [round(float(x), 6) for x in self.model.encode(prefixed_query, normalize_embeddings=True)]

        # a filter query is applied before the kNN search, so only chunks of the candidates compete
        payload: dict[str, Any] = {
            "query": f"{{!knn f=vector_{len(vec)} topK={ALL_CHUNKS}}}{vec}",
            "filter": [f"{{!terms f=battle_id}}{','.join(battle_ids)}"],
            "fields": "battle_id,chunk_index,chunk_text,score",
            "limit": ALL_CHUNKS,
        }

        best: dict[str, list[dict[str, Any]]] = {b_id: [] for b_id in battle_ids}
        for chunk in self.client.post_query(payload)["docs"]:
            if len(best[chunk["battle_id"]]) < per_battle:
                best[chunk["battle_id"]].append(chunk)

        missing = [b_id for b_id, chunks in best.items() if not chunks]
        if missing:
            raise SystemExit(
                f"No {len(vec)}-dimensional chunks in core {self.client.core!r} for: {', '.join(missing)}. "
                f"Index the embeddings of {self.model_name} first (scripts/index_solr.py chunks)."
            )

        return {b_id: _join(chunks) for b_id, chunks in best.items()}

def _join(chunks: list[dict[str, Any]]) -> str:
    """Each chunk is 'header\\nbody' with the same header: keep it once."""
    ordered = sorted(chunks, key=lambda c: c["chunk_index"])
    header = ordered[0]["chunk_text"].partition("\n")[0]
    bodies = [c["chunk_text"].partition("\n")[2] for c in ordered]

    return f"{header}\n" + " [...] ".join(bodies)
