from uuid import UUID

from app.modules.ingestion.chunking import (
    DocumentChunk,
    chunk_document_text,
)
from app.modules.ingestion.extractors import extract_document_text


class DocumentIngestionService:
    """Orchestrate document extraction and chunking."""

    def process_document(
        self,
        *,
        document_id: UUID,
        file_content: bytes,
        content_type: str,
    ) -> list[DocumentChunk]:
        """Extract document text and split it into chunks."""
        extracted_text = extract_document_text(
            file_content=file_content,
            content_type=content_type,
        )

        return chunk_document_text(
            text=extracted_text,
            document_id=document_id,
            content_type=content_type,
        )
