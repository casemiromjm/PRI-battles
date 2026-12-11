"""Retriever registry: maps string names -> Retriever instances."""

from collections.abc import Callable

from pri_battles.retrieval.base import Retriever
from pri_battles.retrieval.lexical import load_paramset_names, SolrParamSetRetriever

def _make_semantic(name: str, model_name: str, k_chunks: int = 200) -> Callable[[], Retriever]:
    def factory() -> Retriever:
        from pri_battles.retrieval.semantic import SemanticRetriever
        return SemanticRetriever(model_name=model_name, name=name, k_chunks=k_chunks)
    return factory

# Register custom M3 retrievers as lazy factories so heavy ML models only load on demand:
CUSTOM_RETRIEVERS: dict[str, Callable[[], Retriever]] = {
    "semantic_e5": _make_semantic("semantic_e5", "intfloat/multilingual_e5_base"),
    "semantic_e5_w80": _make_semantic("semantic_e5_w80", "intfloat/multilingual_e5_base"),
    "semantic_minilm": _make_semantic("semantic_minilm", "all-MiniLM-L6-v2"),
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
