import re
from collections.abc import Sequence

from app.integrations.vectorstores.pinecone import VectorSearchResult


class LexicalReranker:
    """Rerank vector search results using semantic and lexical relevance."""

    def __init__(
        self,
        semantic_weight: float = 0.8,
        lexical_weight: float = 0.2,
    ) -> None:
        if not 0 <= semantic_weight <= 1:
            raise ValueError("semantic_weight must be between 0 and 1.")

        if not 0 <= lexical_weight <= 1:
            raise ValueError("lexical_weight must be between 0 and 1.")

        if not abs(semantic_weight + lexical_weight - 1.0) < 1e-9:
            raise ValueError("Reranking weights must sum to 1.")

        self.semantic_weight = semantic_weight
        self.lexical_weight = lexical_weight

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return set(re.findall(r"\w+", text.lower()))

    def _lexical_score(self, query: str, content: str) -> float:
        query_tokens = self._tokenize(query)

        if not query_tokens:
            return 0.0

        content_tokens = self._tokenize(content)

        matching_tokens = query_tokens.intersection(content_tokens)

        return len(matching_tokens) / len(query_tokens)

    @staticmethod
    def _normalize_semantic_score(score: float) -> float:
        """Normalize cosine similarity from [-1, 1] to [0, 1]."""
        return max(0.0, min(1.0, (score + 1.0) / 2.0))

    def rerank(
        self,
        query: str,
        results: Sequence[VectorSearchResult],
        min_score: float | None = None,
    ) -> list[VectorSearchResult]:
        if not query.strip():
            raise ValueError("Search query cannot be empty.")

        if min_score is not None and not 0.0 <= min_score <= 1.0:
            raise ValueError("min_score must be between 0 and 1.")

        if not results:
            return []

        scored_results = []

        for result in results:
            semantic_score = self._normalize_semantic_score(result.score)
            lexical_score = self._lexical_score(query, result.content)

            combined_score = (
                self.semantic_weight * semantic_score
                + self.lexical_weight * lexical_score
            )

            scored_results.append((combined_score, result))

        scored_results.sort(key=lambda item: item[0], reverse=True)

        return [
            result
            for score, result in scored_results
            if min_score is None or score >= min_score
        ]


    