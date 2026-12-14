"""Listwise LLM re-ranking (RankGPT style).

A first-stage retriever finds the candidates, then one prompt shows the query and all of them to
the LLM, which writes their new order as [3] > [1] > ... It only reorders: it cannot bring in
documents that the first stage missed.
"""

import re

from pri_battles.config import DEFAULT_DEPTH
from pri_battles.llm import OllamaClient
from pri_battles.retrieval.base import QueryResponse, Retriever, SearchResult
from pri_battles.retrieval.passages import PassageSelector

SYSTEM_PROMPT = (
    "You are a search engine that ranks documents by their relevance to a query. "
    "The documents are excerpts of Portuguese Wikipedia articles about historical battles, "
    "and the query is also in Portuguese."
)

USER_PROMPT = """Below are {n} documents, each one identified by a number in square brackets.

{documents}

Query: {query}

Rank the {n} documents above by their relevance to the query, from the most to the least relevant. \
Judge what each document describes, not only whether it repeats the words of the query.
Include every identifier exactly once. Answer only with the ranking, in the format [a] > [b] > [c], \
without any explanation."""

def build_prompt(query: str, passages: list[str]) -> str:
    documents = "\n\n".join(f"[{i}] {passage}" for i, passage in enumerate(passages, start=1))
    return USER_PROMPT.format(n=len(passages), documents=documents, query=query)

def parse_ranking(answer: str, n: int) -> tuple[list[int], list[int]]:
    """'[3] > [1]' -> (0-based order of all n documents, the ones the LLM left out).

    Unknown and repeated identifiers are ignored. Omitted documents go to the end, in their
    original order, so the result is always a complete permutation.
    """
    order: list[int] = []
    for number in re.findall(r"\[(\d+)\]", answer):
        i = int(number) - 1
        if 0 <= i < n and i not in order:
            order.append(i)

    omitted = [i for i in range(n) if i not in order]
    return order + omitted, omitted

class LLMReranker(Retriever):
    def __init__(
        self,
        first_stage: Retriever,
        llm: OllamaClient | None = None,
        passages: PassageSelector | None = None,
        name: str = "llm_rerank",
        candidates: int = 20,
        passages_per_battle: int = 1,
        reverse_input: bool = False,
    ):
        self.name = name
        self.first_stage = first_stage
        self.llm = llm or OllamaClient()
        self.passages = passages or PassageSelector()
        self.candidates = candidates
        self.passages_per_battle = passages_per_battle
        # ablation: show the candidates from last to first, to measure how much the LLM follows the input order
        self.reverse_input = reverse_input

    def search(self, query: str, top_k: int = DEFAULT_DEPTH, filters: list[str] | None = None) -> QueryResponse:
        first = self.first_stage.search(query, top_k=max(top_k, self.candidates), filters=filters)
        head, tail = first.results[: self.candidates], first.results[self.candidates :]

        # below the candidates, the first-stage order is kept
        results = (self._rerank(query, head) if len(head) > 1 else head) + tail

        # the LLM gives an order and not scores, so the score is only the inverse of the rank
        reranked = [
            SearchResult(rank=i, doc_id=r.doc_id, name=r.name, score=1 / i, url=r.url)
            for i, r in enumerate(results[:top_k], start=1)
        ]
        return QueryResponse(results=reranked, num_found=first.num_found)

    def _rerank(self, query: str, hits: list[SearchResult]) -> list[SearchResult]:
        texts = self.passages.select(query, [h.doc_id for h in hits], per_battle=self.passages_per_battle)
        shown = hits[::-1] if self.reverse_input else hits

        answer = self.llm.chat(SYSTEM_PROMPT, build_prompt(query, [texts[h.doc_id] for h in shown]))
        order, omitted = parse_ranking(answer, len(shown))

        if len(omitted) == len(shown):
            print(f"[{self.name}] no ranking in the LLM answer for {query!r}: keeping the first-stage order")
            return hits
        if omitted:
            print(f"[{self.name}] the LLM left out {len(omitted)}/{len(shown)} documents for {query!r}: moved to the end")

        return [shown[i] for i in order]
