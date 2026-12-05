from collections.abc import Sequence
from typing import Protocol

from app.integrations.vectorstores.pinecone import VectorSearchResult


class Reranker(Protocol):
    def rerank(
        self,
        query: str,
        results: Sequence[VectorSearchResult],
        min_score: float | None = None,
    ) -> list[VectorSearchResult]:
        """Reorder retrieved chunks by relevance, optionally filtering by score."""
        ...

