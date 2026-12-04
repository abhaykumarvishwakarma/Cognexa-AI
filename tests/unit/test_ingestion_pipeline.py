from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.models.document import DocumentStatus
from app.modules.ingestion.pipeline import DocumentIngestionPipeline


@pytest.fixture
def pipeline_components() -> dict[str, Any]:
    """Provide mocked dependencies for ingestion pipeline tests."""
    db = MagicMock(spec=Session)
    storage = MagicMock()
    vector_store = MagicMock()
    ingestion_service = MagicMock()
    embedding_service = MagicMock()
    repository = MagicMock()

    document = MagicMock()
    document.id = uuid4()
    document.storage_key = "documents/test-document"
    document.content_type = "text/plain"

    repository.claim_for_processing.return_value = document
    repository.get_for_indexing_update.return_value = document
    repository.update_status.return_value = True

    storage.download_file.return_value = b"Test document content"
    ingestion_service.process_document.return_value = [MagicMock()]
    embedding_service.embed_chunks.return_value = [MagicMock()]
    vector_store.upsert_chunks.return_value = 1

    pipeline = DocumentIngestionPipeline(
        db=db,
        storage=storage,
        vector_store=vector_store,
        ingestion_service=ingestion_service,
        embedding_service=embedding_service,
    )

    pipeline.repository = repository

    return {
        "pipeline": pipeline,
        "db": db,
        "storage": storage,
        "vector_store": vector_store,
        "ingestion_service": ingestion_service,
        "embedding_service": embedding_service,
        "repository": repository,
        "document": document,
    }


def test_process_document_success(
    pipeline_components: dict[str, Any],
) -> None:
    components = pipeline_components

    result = components["pipeline"].process_document(components["document"].id)

    assert result is True

    components["repository"].claim_for_processing.assert_called_once()
    components["storage"].download_file.assert_called_once()
    components["ingestion_service"].process_document.assert_called_once()
    components["embedding_service"].embed_chunks.assert_called_once()

    components["vector_store"].delete_stale_chunks.assert_called_once_with(
        document_id=str(components["document"].id),
        first_stale_chunk_index=1,
    )
    components["vector_store"].upsert_chunks.assert_called_once()

    components["repository"].update_status.assert_called_once_with(
        components["document"].id,
        DocumentStatus.INDEXED,
    )

    components["repository"].get_for_indexing_update.assert_called_once_with(
        components["document"].id
    )

    assert components["db"].commit.call_count == 2


def test_process_document_not_claimed(
    pipeline_components: dict[str, Any],
) -> None:
    components = pipeline_components
    components["repository"].claim_for_processing.return_value = None

    result = components["pipeline"].process_document(uuid4())

    assert result is False

    components["storage"].download_file.assert_not_called()
    components["vector_store"].upsert_chunks.assert_not_called()
    components["db"].rollback.assert_called_once()


def test_process_document_extraction_failure(
    pipeline_components: dict[str, Any],
) -> None:
    components = pipeline_components

    components["ingestion_service"].process_document.side_effect = ValueError(
        "Document extraction failed"
    )

    with pytest.raises(ValueError, match="Document extraction failed"):
        components["pipeline"].process_document(components["document"].id)

    components["repository"].update_status.assert_called_once_with(
        components["document"].id,
        DocumentStatus.FAILED,
    )

    components["db"].rollback.assert_called()


def test_process_document_pinecone_failure(
    pipeline_components: dict[str, Any],
) -> None:
    components = pipeline_components

    components["vector_store"].upsert_chunks.side_effect = RuntimeError("Pinecone upsert failed")

    with pytest.raises(RuntimeError, match="Pinecone upsert failed"):
        components["pipeline"].process_document(components["document"].id)

    components["repository"].update_status.assert_called_once_with(
        components["document"].id,
        DocumentStatus.FAILED,
    )

    components["db"].rollback.assert_called()


def test_process_document_does_not_delete_stale_chunks_on_upsert_failure(
    pipeline_components: dict[str, Any],
) -> None:
    components = pipeline_components

    components["vector_store"].upsert_chunks.side_effect = RuntimeError("Pinecone upsert failed")

    with pytest.raises(RuntimeError, match="Pinecone upsert failed"):
        components["pipeline"].process_document(components["document"].id)

    components["vector_store"].delete_stale_chunks.assert_not_called()


def test_process_document_skips_indexing_when_document_is_not_available(
    pipeline_components: dict[str, Any],
) -> None:
    components = pipeline_components

    components["repository"].get_for_indexing_update.return_value = None

    result = components["pipeline"].process_document(
        components["document"].id
    )

    assert result is False

    components["repository"].get_for_indexing_update.assert_called_once_with(
        components["document"].id
    )

    components["vector_store"].upsert_chunks.assert_not_called()
    components["vector_store"].delete_stale_chunks.assert_not_called()

    components["repository"].update_status.assert_not_called()
    components["db"].rollback.assert_called()


