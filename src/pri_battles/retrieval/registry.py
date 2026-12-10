"""Retriever registry: maps string names -> Retriever instances."""

from collections.abc import Callable

from pri_battles.retrieval.base import Retriever
from pri_battles.retrieval.lexical import load_paramset_names, SolrParamSetRetriever

def _make_semantic_e5() -> Retriever:
    # TODO: make it possible to create different SemanticRetriever s with other models
    from pri_battles.retrieval.semantic import SemanticRetriever
    return SemanticRetriever(name="semantic_e5")

def _make_semantic_e5_w80() -> Retriever:
    from pri_battles.retrieval.semantic import SemanticRetriever
    return SemanticRetriever(name="semantic_e5_w80", k_chunks=400)

# Register custom M3 retrievers as lazy factories so heavy ML models only load on demand:
CUSTOM_RETRIEVERS: dict[str, Callable[[], Retriever]] = {
    "semantic_e5": _make_semantic_e5,
    "semantic_e5_w80": _make_semantic_e5_w80
    # "hybrid_rrf": lambda: HybridRRFRetriever(),
}

def list_retrievers() -> list[str]:
    names = load_paramset_names()
    for name in CUSTOM_RETRIEVERS:
        if name not in names:
            names.append(name)

    return names

def get_retriever(name: str) -> Retriever:
    if name in CUSTOM_RETRIEVERS:
        return CUSTOM_RETRIEVERS[name]()
    if name in load_paramset_names():
        return SolrParamSetRetriever(param_set=name)

    available = ", ".join(list_retrievers())
    raise KeyError(f"Unknown retriever {name!r}. Available: {available}")
