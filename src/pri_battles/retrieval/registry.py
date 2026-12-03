"""Retriever registry: maps string names -> Retriever instances."""

from collections.abc import Callable

from pri_battles.retrieval.base import Retriever
from pri_battles.retrieval.lexical import load_paramset_names, SolrParamSetRetriever

# Register custom M3 retrievers as lazy factories so heavy ML models only load on demand:
CUSTOM_RETRIEVERS: dict[str, Callable[[], Retriever]] = {
    # "semantic": lambda: SemanticRetriever(),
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
