from typing import Any
from sentence_transformers import SentenceTransformer

from pri_battles.retrieval.base import Retriever
from pri_battles.retrieval import SearchResult, QueryResponse
from pri_battles.config import DEFAULT_MODEL, SOLR_CHUNKS_CORE, DEFAULT_DEPTH
from pri_battles.solr_client import SolrClient
from pri_battles.indexing.embeddings import query_prefix

class SemanticRetriever(Retriever):
    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        client: SolrClient | None = None,
        name: str = "semantic_e5",
        k_chunks: int = 200
    ):
        self.name = name
        self.model_name = model_name
        self.client = client or SolrClient(core=SOLR_CHUNKS_CORE)
        self.k_chunks = k_chunks
        self.model = SentenceTransformer(model_name)

    def search(
        self,
        query: str,
        top_k: int = DEFAULT_DEPTH,
        filters: list[str] | None = None,
    ) -> QueryResponse:
        prefixed_query = f"{query_prefix(self.model_name)}{query}"
        vec = [round(float(x), 6) for x in self.model.encode(prefixed_query, normalize_embeddings=True)]
        k = max(self.k_chunks, top_k*10)

        vector_field = f"vector_{len(vec)}"
        payload: dict[str, Any] = {
            "query":f"{{!knn f={vector_field} topK={k}}}{vec}",
            "fields": "battle_id,name,score,wikipedia_url",
            "limit": k
        }
        if filters:
            payload["filter"] = filters

        resp = self.client.post_query(payload)

        # having a set is great because its lookup is much faster than a lookup in an array
        seen: set[str] = set()
        results: list[SearchResult] = []
        for doc in resp['docs']:
            b_id = doc["battle_id"]

            if b_id in seen: continue

            seen.add(b_id)
            results.append(
                SearchResult(
                    rank=len(results)+1,
                    doc_id=b_id,
                    name=doc["name"],
                    score=doc["score"],
                    url=doc["wikipedia_url"]
                )
            )

            if len(results) >= top_k: break

        return QueryResponse(results=results, num_found=len(results))
