"""Retriever registry: maps string names -> Retriever instances."""

from collections.abc import Callable
from typing import Any

from pri_battles.retrieval.base import Retriever
from pri_battles.retrieval.lexical import load_paramset_names, SolrParamSetRetriever

def _make_semantic(name: str, model_name: str, k_chunks: int = 200) -> Callable[[], Retriever]:
    def factory() -> Retriever:
        from pri_battles.retrieval.semantic import SemanticRetriever
        return SemanticRetriever(model_name=model_name, name=name, k_chunks=k_chunks)
    return factory

def _make_llm_rerank(name: str, think: bool = False, num_ctx: int = 10240, **options: Any) -> Callable[[], Retriever]:
    """setup_b re-ranked by a local LLM. `options` are passed to LLMReranker.

    num_ctx: 20 candidates with 1 passage take ~8k tokens. A larger context uses more GPU memory,
    and what does not fit in the GPU runs on the CPU, several times slower.
    """
    def factory() -> Retriever:
        from pri_battles.llm import OllamaClient
        from pri_battles.retrieval.rerank import LLMReranker
        return LLMReranker(SolrParamSetRetriever("setup_b"), llm=OllamaClient(think=think, num_ctx=num_ctx), name=name, **options)
    return factory

def _make_prf(name: str, **options: Any) -> Callable[[], Retriever]:
    """setup_b with pseudo-relevance feedback (RM3). `options` are passed to PRFRetriever."""
    def factory() -> Retriever:
        from pri_battles.retrieval.prf import PRFRetriever
        return PRFRetriever(param_set="setup_b", name=name, **options)
    return factory

def _make_cross_encoder(name: str, model_name: str, **options: Any) -> Callable[[], Retriever]:
    """setup_b candidates reranked by a pretrained pair-scoring cross-encoder."""
    def factory() -> Retriever:
        from pri_battles.retrieval.cross_encoder import CrossEncoderReranker
        return CrossEncoderReranker(
            SolrParamSetRetriever("setup_b"), model_name=model_name, name=name, **options
        )
    return factory

# Register custom M3 retrievers as lazy factories so heavy ML models only load on demand:
CUSTOM_RETRIEVERS: dict[str, Callable[[], Retriever]] = {
    "semantic_e5": _make_semantic("semantic_e5", "intfloat/multilingual-e5-base"),
    "semantic_e5_w80": _make_semantic("semantic_e5_w80", "intfloat/multilingual-e5-base"),
    "semantic_minilm": _make_semantic("semantic_minilm", "all-MiniLM-L6-v2"),
    # Both are pretrained multilingual relevance rerankers; same pipeline for model comparison.
    "cross_encoder_bge_m3": _make_cross_encoder(
        "cross_encoder_bge_m3", "BAAI/bge-reranker-v2-m3"
    ),
    "cross_encoder_gte_multi": _make_cross_encoder(
        "cross_encoder_gte_multi", "Alibaba-NLP/gte-multilingual-reranker-base"
    ),
    "llm_rerank": _make_llm_rerank("llm_rerank"),
    # ablations of llm_rerank, changing one thing at a time
    "llm_rerank_c10": _make_llm_rerank("llm_rerank_c10", candidates=10),
    "llm_rerank_p2": _make_llm_rerank("llm_rerank_p2", passages_per_battle=2, num_ctx=16384),
    "llm_rerank_rev": _make_llm_rerank("llm_rerank_rev", reverse_input=True),
    "llm_rerank_think": _make_llm_rerank("llm_rerank_think", think=True, num_ctx=16384),
    # pseudo-relevance feedback: 10 feedback documents, 10 terms, lambda = 0.5 (original query weight)
    "prf": _make_prf("prf", fb_docs=10, fb_terms=10, orig_weight=0.5),
    # ablations of prf, changing one thing at a time
    "prf_d5": _make_prf("prf_d5", fb_docs=5, fb_terms=10, orig_weight=0.5),
    "prf_t20": _make_prf("prf_t20", fb_docs=10, fb_terms=20, orig_weight=0.5),
    "prf_l07": _make_prf("prf_l07", fb_docs=10, fb_terms=10, orig_weight=0.7),
    "prf_idf": _make_prf("prf_idf", fb_docs=10, fb_terms=10, orig_weight=0.5, idf=True),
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
