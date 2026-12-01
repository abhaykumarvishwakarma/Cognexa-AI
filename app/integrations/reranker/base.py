from collections.abc import Sequence
from typing import Protocol

from app.integrations.vectorstores.pinecone import VectorSearchResult


class Reranker(Protocol):
    def rerank(
        self,
        query: str,
        results: Sequence[VectorSearchResult],
    ) -> list[VectorSearchResult]:
        """Reorder retrieved chunks by relevance to the query."""
        ...

