import json
from typing import Any

from pri_battles.config import DEFAULT_DEPTH, SETUPS_PATH
from pri_battles.solr_client import SolrClient
from pri_battles.retrieval.base import Retriever, QueryResponse, SearchResult

class SolrParamSetRetriever(Retriever):
    def __init__(self, param_set: str, client: SolrClient | None = None, extra_params: dict[str, Any] | None = None, name: str | None = None):
        self.param_set = param_set
        self.name = name or param_set
        self.client = client or SolrClient()
        self.extra_params = extra_params or {}

    def search(self, query: str, top_k: int = DEFAULT_DEPTH, filters: list[str] | None = None) -> QueryResponse:
        params = {
            "q": query,
            "useParams": self.param_set,
            "rows": top_k,
            "fl": "id,name,score,wikipedia_url",
            **self.extra_params,
        }

        if filters:
            params["fq"] = filters

        resp = self.client.select(params)
        results = [
            SearchResult(
                rank=i+1,
                doc_id=d["id"],
                name=d["name"],
                score=float(d["score"]),
                url=d.get("wikipedia_url", ""),
            ) for i, d in enumerate(resp["docs"])
        ]

        return QueryResponse(results=results, num_found=int(resp["numFound"]))

def load_paramset_names() -> list[str]:
    """Return every setup name defined in solr/setups.json (ignores setups starting with _)."""

    raw = json.loads(SETUPS_PATH.read_text(encoding="utf-8"))
    return [k for k in raw if not k.startswith("_")]
