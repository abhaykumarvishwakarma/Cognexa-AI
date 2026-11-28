from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.integrations.embeddings.base import EmbeddingProvider
from app.integrations.embeddings.factory import create_embedding_provider
from app.modules.ingestion.chunking import DocumentChunk


@dataclass(frozen=True, slots=True)
class EmbeddedChunk:
    """A document chunk enriched with its embedding vector."""

    document_id: UUID
    chunk_index: int
    page_number: int | None
    content: str
    token_count: int
    embedding: list[float]


class ChunkEmbeddingService:
    """Generate embeddings and associate them with document chunks."""

    def __init__(
        self,
        embedding_service: EmbeddingProvider | None = None,
    ) -> None:
        self.embedding_service = (
            embedding_service if embedding_service is not None else create_embedding_provider()
        )

    def embed_chunks(
        self,
        chunks: Sequence[DocumentChunk],
    ) -> list[EmbeddedChunk]:
        """Generate embeddings while preserving chunk metadata."""
        if not chunks:
            return []

        texts = [chunk.content for chunk in chunks]
        embeddings = self.embedding_service.embed_texts(texts)

        if len(embeddings) != len(chunks):
            raise ValueError("Embedding count does not match document chunk count.")

        embedded_chunks: list[EmbeddedChunk] = []

        for chunk, embedding in zip(chunks, embeddings, strict=True):
            if len(embedding) != self.embedding_service.dimensions:
                raise ValueError("Embedding dimension does not match provider configuration.")

            embedded_chunks.append(
                EmbeddedChunk(
                    document_id=chunk.document_id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=embedding,
                )
            )

        return embedded_chunks
