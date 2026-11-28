import math
from typing import Any

import httpx

from app.core.config import settings


class OllamaEmbeddingError(Exception):
    """Raised when the Ollama embedding request fails."""


class OllamaEmbeddingService:
    """Generate embeddings using a locally hosted Ollama model."""

    def __init__(self) -> None:
        self.model = settings.ollama_embedding_model
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.dimensions = 1024
        self.timeout = settings.ollama_embedding_timeout_seconds

    def embed_text(self, text: str) -> list[float]:
        """Generate an embedding for one text."""
        return self.embed_texts([text])[0]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of texts."""
        if not texts:
            return []

        if any(not text.strip() for text in texts):
            raise ValueError("Embedding input cannot contain empty text.")

        try:
            response = httpx.post(
                f"{self.base_url}/api/embed",
                json={
                    "model": self.model,
                    "input": texts,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            result: dict[str, Any] = response.json()

        except httpx.TimeoutException as exc:
            raise OllamaEmbeddingError("Ollama embedding request timed out.") from exc
        except httpx.HTTPError as exc:
            raise OllamaEmbeddingError(f"Ollama embedding request failed: {exc}") from exc

        embeddings = result.get("embeddings")

        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise OllamaEmbeddingError("Ollama returned an unexpected number of embeddings.")

        validated: list[list[float]] = []

        for embedding in embeddings:
            if not isinstance(embedding, list):
                raise OllamaEmbeddingError("Invalid embedding format.")

            vector = [float(value) for value in embedding]

            if len(vector) != self.dimensions:
                raise OllamaEmbeddingError(
                    f"Expected {self.dimensions} dimensions, received {len(vector)}."
                )

            if not all(math.isfinite(value) for value in vector):
                raise OllamaEmbeddingError("Embedding contains non-finite values.")

            validated.append(vector)

        return validated

    def embed_query(self, query: str) -> list[float]:
        """Generate an instruction-aware embedding for a search query."""
        if not query.strip():
            raise ValueError("Search query cannot be empty.")

        instructed_query = (
            "Instruct: Given an enterprise document search query, "
            "retrieve relevant passages that answer the query\n"
            f"Query: {query}"
        )

        return self.embed_text(instructed_query)
