from datetime import UTC, datetime
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, select

from app.core.security import create_access_token
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.user import User
from app.db.session import SessionLocal
from app.main import app
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.auth.service import AuthService
from app.modules.generation.schemas import (
    CitationReference,
    CitationValidationResult,
)

PASSWORD = SecretStr("SecurePassword@123")


def create_test_user() -> UUID:
    email = f"{uuid4().hex}@example.com"

    with SessionLocal() as db:
        user = AuthService(db).register_user(
            UserRegisterRequest(
                email=email,
                full_name="Conversation API Test",
                password=PASSWORD,
            )
        )
        return user.id


def auth_headers(user_id: UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def cleanup_test_data(
    *,
    user_ids: list[UUID],
    conversation_ids: list[UUID],
) -> None:
    with SessionLocal() as db:
        if conversation_ids:
            db.execute(
                delete(Conversation).where(
                    Conversation.id.in_(conversation_ids)
                )
            )

        if user_ids:
            db.execute(delete(User).where(User.id.in_(user_ids)))

        db.commit()


def create_test_conversation(user_id: UUID) -> UUID:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/conversations",
            json={"title": "Message Integration Test"},
            headers=auth_headers(user_id),
        )

    assert response.status_code == 201
    return UUID(response.json()["id"])


def test_user_creates_and_retrieves_conversation() -> None:
    user_id = create_test_user()
    conversation_id: UUID | None = None

    try:
        with TestClient(app) as client:
            create_response = client.post(
                "/api/v1/conversations",
                json={"title": "Integration Test Conversation"},
                headers=auth_headers(user_id),
            )

            assert create_response.status_code == 201
            created = create_response.json()
            conversation_id = UUID(created["id"])

            assert created["title"] == "Integration Test Conversation"

            retrieve_response = client.get(
                f"/api/v1/conversations/{conversation_id}",
                headers=auth_headers(user_id),
            )

        assert retrieve_response.status_code == 200
        retrieved = retrieve_response.json()
        assert retrieved["id"] == str(conversation_id)
        assert retrieved["title"] == "Integration Test Conversation"
        assert retrieved["messages"] == []

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id] if conversation_id else [],
        )


def test_user_lists_only_their_own_conversations() -> None:
    first_user_id = create_test_user()
    second_user_id = create_test_user()
    conversation_ids: list[UUID] = []

    try:
        with TestClient(app) as client:
            first_response = client.post(
                "/api/v1/conversations",
                json={"title": "First User Conversation"},
                headers=auth_headers(first_user_id),
            )
            second_response = client.post(
                "/api/v1/conversations",
                json={"title": "Second User Conversation"},
                headers=auth_headers(second_user_id),
            )

            assert first_response.status_code == 201
            assert second_response.status_code == 201

            first_id = UUID(first_response.json()["id"])
            second_id = UUID(second_response.json()["id"])
            conversation_ids.extend([first_id, second_id])

            list_response = client.get(
                "/api/v1/conversations",
                headers=auth_headers(first_user_id),
            )

        assert list_response.status_code == 200
        data = list_response.json()

        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["id"] == str(first_id)

    finally:
        cleanup_test_data(
            user_ids=[first_user_id, second_user_id],
            conversation_ids=conversation_ids,
        )


@patch("app.modules.conversation.service.GenerationService")
def test_send_message_persists_user_and_assistant_messages(
    generation_service_mock: MagicMock,
) -> None:
    user_id = create_test_user()
    conversation_id = create_test_conversation(user_id)

    generation_service_mock.return_value.generate.return_value = (
        CitationValidationResult(
            answer="The policy allows remote work. [S1]",
            citations=[
                CitationReference(
                    source_id="S1",
                    document_id=str(uuid4()),
                    vector_id="test-vector-1",
                    chunk_index=0,
                    page_number=1,
                )
            ],
            invalid_citations=[],
            has_citations=True,
            is_valid=True,
        )
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "What is the remote work policy?"},
                headers=auth_headers(user_id),
            )

        assert response.status_code == 201
        data = response.json()

        assert data["user_message"]["role"] == "user"
        assert data["user_message"]["content"] == (
            "What is the remote work policy?"
        )

        assert data["assistant_message"]["role"] == "assistant"
        assert data["assistant_message"]["content"] == (
            "The policy allows remote work. [S1]"
        )
        assert len(data["assistant_message"]["citations"]) == 1

        with SessionLocal() as db:
            messages = db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.sequence_number)
            ).all()

        assert len(messages) == 2
        assert messages[0].role == "user"
        assert messages[1].role == "assistant"
        assert messages[0].sequence_number == 1
        assert messages[1].sequence_number == 2

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id],
        )


def test_messages_are_retrieved_in_sequence_order() -> None:
    user_id = create_test_user()
    conversation_id = create_test_conversation(user_id)

    timestamp = datetime.now(UTC)

    try:
        # Insert messages in reverse sequence order deliberately.
        with SessionLocal() as db:
            db.add_all(
                [
                    Message(
                        conversation_id=conversation_id,
                        sequence_number=2,
                        role="assistant",
                        content="Assistant response.",
                        citations=[],
                        created_at=timestamp,
                    ),
                    Message(
                        conversation_id=conversation_id,
                        sequence_number=1,
                        role="user",
                        content="User question.",
                        citations=[],
                        created_at=timestamp,
                    ),
                ]
            )
            db.commit()

        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/conversations/{conversation_id}/messages",
                headers=auth_headers(user_id),
            )

        assert response.status_code == 200

        messages = response.json()["items"]

        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[1]["role"] == "assistant"
        assert messages[0]["content"] == "User question."
        assert messages[1]["content"] == "Assistant response."

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id],
        )


def test_user_cannot_access_another_users_conversation() -> None:
    first_user_id = create_test_user()
    second_user_id = create_test_user()
    conversation_id = create_test_conversation(first_user_id)

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/conversations/{conversation_id}",
                headers=auth_headers(second_user_id),
            )

            messages_response = client.get(
                f"/api/v1/conversations/{conversation_id}/messages",
                headers=auth_headers(second_user_id),
            )

        assert response.status_code == 404
        assert messages_response.status_code == 404

    finally:
        cleanup_test_data(
            user_ids=[first_user_id, second_user_id],
            conversation_ids=[conversation_id],
        )


def test_deleting_conversation_deletes_its_messages() -> None:
    user_id = create_test_user()
    conversation_id = create_test_conversation(user_id)

    try:
        # Insert messages into the conversation.
        with SessionLocal() as db:
            db.add_all(
                [
                    Message(
                        conversation_id=conversation_id,
                        sequence_number=1,
                        role="user",
                        content="Test question.",
                        citations=[],
                    ),
                    Message(
                        conversation_id=conversation_id,
                        sequence_number=2,
                        role="assistant",
                        content="Test answer.",
                        citations=[],
                    ),
                ]
            )
            db.commit()

        with SessionLocal() as db:
            before_count = len(
                db.scalars(
                    select(Message).where(
                        Message.conversation_id == conversation_id
                    )
                ).all()
            )

        assert before_count == 2

        # Delete the conversation through the API.
        with TestClient(app) as client:
            response = client.delete(
                f"/api/v1/conversations/{conversation_id}",
                headers=auth_headers(user_id),
            )

        assert response.status_code == 204

        # Verify that the database no longer contains its messages.
        with SessionLocal() as db:
            remaining_messages = db.scalars(
                select(Message).where(
                    Message.conversation_id == conversation_id
                )
            ).all()

            remaining_conversation = db.get(
                Conversation,
                conversation_id,
            )

        assert remaining_messages == []
        assert remaining_conversation is None

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id],
        )
