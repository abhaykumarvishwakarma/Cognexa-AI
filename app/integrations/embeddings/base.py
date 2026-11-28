from typing import Protocol


class EmbeddingProvider(Protocol):
    """Interface implemented by all embedding providers."""

    @property
    def dimensions(self) -> int:
        """Return the embedding vector dimensions."""
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a search query."""
        ...
