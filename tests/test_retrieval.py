"""Unit tests for the retrieval registry, data models, and pool parsing."""

import unittest

from pri_battles.evaluation.pool import _format_pooled, _parse_pooled
from pri_battles.indexing.embeddings import _embedding_cache_path
from pri_battles.retrieval import SearchResult, get_retriever, list_retrievers


class TestRetrievalAndPool(unittest.TestCase):
    def test_registry_discovers_paramsets(self) -> None:
        names = list_retrievers()
        self.assertIn("setup_a", names)
        self.assertIn("setup_b", names)
        self.assertEqual(get_retriever("setup_b").name, "setup_b")

    def test_unknown_retriever_raises_key_error(self) -> None:
        with self.assertRaises(KeyError):
            get_retriever("nonexistent_retriever")

    def test_search_result_schema(self) -> None:
        hit = SearchResult(rank=1, doc_id="Q123", name="Batalha de Teste", score=4.2, url="https://example.org")
        self.assertEqual(
            hit.to_dict(),
            {"rank": 1, "id": "Q123", "name": "Batalha de Teste", "score": 4.2, "url": "https://example.org"},
        )

    def test_pool_parsing_legacy_and_new(self) -> None:
        legacy_row = {"rank_A": "2", "rank_B": "1"}
        self.assertEqual(_parse_pooled(legacy_row), {"setup_a": 2, "setup_b": 1})

        modern_row = {"pooled_by": "semantic:3,setup_b:1"}
        parsed = _parse_pooled(modern_row)
        self.assertEqual(parsed, {"semantic": 3, "setup_b": 1})
        self.assertEqual(_format_pooled(parsed), "semantic:3,setup_b:1")

    def test_embedding_cache_path(self) -> None:
        p = _embedding_cache_path("intfloat/multilingual-e5-base")
        self.assertEqual(p.name, "intfloat__multilingual-e5-base.json")


if __name__ == "__main__":
    unittest.main()
