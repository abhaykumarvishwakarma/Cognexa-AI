from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import uuid4

from app.db.models.user import User
from app.integrations.vectorstores.pinecone import VectorSearchResult
from app.modules.retrieval.service import RetrievalService


def create_user(role_name: str) -> User:
    """Create a lightweight user with the requested role."""
    user = SimpleNamespace(
        id=uuid4(),
        roles=[SimpleNamespace(role=SimpleNamespace(name=role_name))],
    )
    return cast(User, user)


def create_search_result(document_id: str) -> VectorSearchResult:
    """Create a sample Pinecone search result."""
    return VectorSearchResult(
        vector_id=f"{document_id}:0",
        document_id=document_id,
        chunk_index=0,
        page_number=1,
        content="Cognexa AI enterprise document content.",
        token_count=10,
        score=0.95,
    )


def create_service() -> RetrievalService:
    """Create a retrieval service with mocked external dependencies."""
    embedding_provider = MagicMock()
    embedding_provider.embed_query.return_value = [0.1, 0.2, 0.3]

    vector_store = MagicMock()

    service = RetrievalService(
        db=MagicMock(),
        embedding_provider=embedding_provider,
        vector_store=vector_store,
    )

    return service


def test_admin_can_search_all_indexed_documents() -> None:
    service = create_service()
    admin = create_user("admin")

    document_id = uuid4()
    document_ids = [document_id]

    cast(Any, service.repository).list_all_indexed_ids = MagicMock(return_value=document_ids)
    cast(Any, service.repository).list_accessible_indexed_ids = MagicMock()

    result = create_search_result(str(document_id))
    cast(Any, service.vector_store).search.return_value = [result]

    results = service.search(admin, "What is Cognexa AI?")

    assert results == [result]

    cast(Any, service.repository).list_all_indexed_ids.assert_called()
    cast(Any, service.repository).list_accessible_indexed_ids.assert_not_called()

    cast(Any, service.vector_store).search.assert_called_once_with(
        query_embedding=[0.1, 0.2, 0.3],
        allowed_document_ids=[str(document_id)],
        top_k=5,
    )


def test_employee_can_search_only_authorized_documents() -> None:
    service = create_service()
    employee = create_user("employee")

    document_id = uuid4()
    document_ids = [document_id]

    cast(Any, service.repository).list_accessible_indexed_ids = MagicMock(return_value=document_ids)
    cast(Any, service.repository).list_all_indexed_ids = MagicMock()

    result = create_search_result(str(document_id))
    cast(Any, service.vector_store).search.return_value = [result]

    results = service.search(employee, "Find the leave policy.")

    assert results == [result]

    cast(Any, service.repository).list_accessible_indexed_ids.assert_called_with(employee.id)

    cast(Any, service.repository).list_all_indexed_ids.assert_not_called()

    cast(Any, service.vector_store).search.assert_called_once_with(
        query_embedding=[0.1, 0.2, 0.3],
        allowed_document_ids=[str(document_id)],
        top_k=5,
    )


def test_user_without_permissions_does_not_trigger_search() -> None:
    service = create_service()
    employee = create_user("employee")

    cast(Any, service.repository).list_accessible_indexed_ids = MagicMock(return_value=[])

    results = service.search(employee, "Search internal policies.")

    assert results == []

    cast(Any, service.repository).list_accessible_indexed_ids.assert_called_once_with(employee.id)

    cast(Any, service.embedding_provider).embed_query.assert_not_called()
    cast(Any, service.vector_store).search.assert_not_called()


def test_unauthorized_pinecone_results_are_discarded() -> None:
    service = create_service()
    employee = create_user("employee")

    authorized_id = uuid4()
    unauthorized_id = uuid4()

    cast(Any, service.repository).list_accessible_indexed_ids = MagicMock(
        return_value=[authorized_id]
    )
    authorized_result = create_search_result(str(authorized_id))
    unauthorized_result = create_search_result(str(unauthorized_id))

    cast(Any, service.vector_store).search.return_value = [
        authorized_result,
        unauthorized_result,
    ]

    results = service.search(employee, "Search internal policies.")

    assert results == [authorized_result]

    cast(Any, service.vector_store).search.assert_called_once_with(
        query_embedding=[0.1, 0.2, 0.3],
        allowed_document_ids=[str(authorized_id)],
        top_k=5,
    )


def test_revoked_permission_removes_retrieved_results() -> None:
    service = create_service()
    employee = create_user("employee")

    document_id = uuid4()

    cast(Any, service.repository).list_accessible_indexed_ids = MagicMock(
        side_effect=[
            [document_id],
            [],
        ]
    )

    result = create_search_result(str(document_id))
    cast(Any, service.vector_store).search.return_value = [result]

    results = service.search(employee, "Search internal policies.")

    assert results == []

    assert cast(Any, service.repository).list_accessible_indexed_ids.call_count == 2

    cast(Any, service.vector_store).search.assert_called_once()
