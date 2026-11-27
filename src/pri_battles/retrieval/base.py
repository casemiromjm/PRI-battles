"""Base types and Retriever shared by all approaches."""

from dataclasses import dataclass
from typing import Any
from abc import ABC, abstractmethod

@dataclass(frozen=True)
class SearchResult():
    rank: int
    doc_id: str
    name: str
    score: float
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Matches the existing schema"""
        return {
            "rank": self.rank,
            "id": self.doc_id,
            "name": self.name,
            "score": self.score,
            "url": self.url,
        }

@dataclass(frozen=True)
class QueryResponse():
    results: list[SearchResult]
    num_found: int

class Retriever(ABC):
    name: str

    @abstractmethod
    def search(self, query: str, top_k: int = 20, filters: list[str] | None = None,) -> QueryResponse:
        ...
