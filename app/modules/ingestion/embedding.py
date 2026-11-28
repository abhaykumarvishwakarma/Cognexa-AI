
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.integrations.embeddings.bedrock import BedrockEmbeddingService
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
        embedding_service: BedrockEmbeddingService | None = None,
    ) -> None:
        self.embedding_service = (
            embedding_service
            if embedding_service is not None
            else BedrockEmbeddingService()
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
            raise ValueError(
                "Embedding count does not match document chunk count."
            )

        return [
            EmbeddedChunk(
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                content=chunk.content,
                token_count=chunk.token_count,
                embedding=embedding,
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
