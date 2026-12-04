from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models.document import DocumentStatus
from app.db.repositories.document_repository import DocumentRepository
from app.integrations.storage.s3 import S3Storage
from app.integrations.vectorstores.pinecone import PineconeVectorStore
from app.modules.ingestion.embedding import ChunkEmbeddingService
from app.modules.ingestion.service import DocumentIngestionService


class DocumentIngestionPipeline:
    """Coordinate document processing across storage, embeddings, and vector DB."""

    def __init__(
        self,
        db: Session,
        storage: S3Storage | None = None,
        vector_store: PineconeVectorStore | None = None,
        ingestion_service: DocumentIngestionService | None = None,
        embedding_service: ChunkEmbeddingService | None = None,
    ) -> None:
        self.db = db
        self.repository = DocumentRepository(db)
        self.storage = storage if storage is not None else S3Storage()
        self.vector_store = vector_store if vector_store is not None else PineconeVectorStore()
        self.ingestion_service = (
            ingestion_service if ingestion_service is not None else DocumentIngestionService()
        )
        self.embedding_service = (
            embedding_service if embedding_service is not None else ChunkEmbeddingService()
        )

    def process_document(self, document_id: UUID) -> bool:
        """Process one eligible document.

        Returns False if the document is missing, locked, or ineligible.
        Raises an exception if processing fails.
        """
        document = self.repository.claim_for_processing(document_id)

        if document is None:
            self.db.rollback()
            return False

        # Commit the claim before making external service calls.
        self.db.commit()

        try:
            file_content = self.storage.download_file(document.storage_key)

            chunks = self.ingestion_service.process_document(
                document_id=document.id,
                file_content=file_content,
                content_type=document.content_type,
            )

            if not chunks:
                raise ValueError("Document extraction produced no chunks.")

            embedded_chunks = self.embedding_service.embed_chunks(chunks)

            if not embedded_chunks:
                raise ValueError("Document embedding produced no vectors.")

            # Acquire the document lock before modifying its Pinecone vectors.
            locked_document = self.repository.get_for_indexing_update(document.id)

            if locked_document is None:
                self.db.rollback()
                return False

            # Upsert first using deterministic vector IDs.
            upserted_count = self.vector_store.upsert_chunks(embedded_chunks)

            if upserted_count != len(embedded_chunks):
                raise RuntimeError("Pinecone upsert count does not match embedded chunk count.")

            # Remove obsolete chunks only after successful upsert.
            self.vector_store.delete_stale_chunks(
                document_id=str(locked_document.id),
                first_stale_chunk_index=len(embedded_chunks),
            )

            updated = self.repository.update_status(
                locked_document.id,
                DocumentStatus.INDEXED,
            )

            if not updated:
                raise RuntimeError("Document record disappeared before indexing completed.")

            # Release the document lock after committing the indexed status.
            self.db.commit()
            return True

        except Exception:
            self.db.rollback()

            try:
                self.repository.update_status(
                    document_id,
                    DocumentStatus.FAILED,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()

            raise
