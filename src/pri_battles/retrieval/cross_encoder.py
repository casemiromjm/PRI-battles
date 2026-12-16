"""Cross-encoder reranking of first-stage battle candidates."""

from typing import Any

from pri_battles.config import DEFAULT_DEPTH
from pri_battles.retrieval.base import QueryResponse, Retriever, SearchResult
from pri_battles.retrieval.passages import PassageSelector


class CrossEncoderReranker(Retriever):
    """Score query/passage pairs jointly and reorder the first-stage candidates."""

    def __init__(
        self,
        first_stage: Retriever,
        model_name: str,
        name: str,
        passages: PassageSelector | None = None,
        candidates: int = 20,
        passages_per_battle: int = 1,
        max_length: int = 512,
        batch_size: int = 16,
        model: Any | None = None,
    ):
        # Import lazily so other retrievers don't load the ML stack unnecessarily.
        if model is None:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder(model_name, max_length=max_length)

        self.name = name
        self.model_name = model_name
        self.model = model
        self.first_stage = first_stage
        self.passages = passages or PassageSelector()
        self.candidates = candidates
        self.passages_per_battle = passages_per_battle
        self.batch_size = batch_size

    def search(
        self,
        query: str,
        top_k: int = DEFAULT_DEPTH,
        filters: list[str] | None = None,
    ) -> QueryResponse:
        first = self.first_stage.search(query, top_k=max(top_k, self.candidates), filters=filters)
        head = first.results[: self.candidates]
        tail = first.results[self.candidates :]

        if len(head) > 1:
            texts = self.passages.select(
                query, [hit.doc_id for hit in head], per_battle=self.passages_per_battle
            )
            pairs = [(query, texts[hit.doc_id]) for hit in head]
            scores = self.model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)
            ranked_head = sorted(zip(head, scores), key=lambda item: float(item[1]), reverse=True)
            results = [hit for hit, _score in ranked_head] + tail
            score_by_id = {hit.doc_id: float(score) for hit, score in ranked_head}
        else:
            results = head + tail
            score_by_id = {hit.doc_id: hit.score for hit in results}

        output = [
            SearchResult(
                rank=rank,
                doc_id=hit.doc_id,
                name=hit.name,
                score=score_by_id.get(hit.doc_id, hit.score),
                url=hit.url,
            )
            for rank, hit in enumerate(results[:top_k], start=1)
        ]
        return QueryResponse(results=output, num_found=first.num_found)
