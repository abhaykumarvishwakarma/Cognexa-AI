from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.security import create_access_token
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.user import User
from app.db.session import SessionLocal
from app.main import app
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.auth.service import AuthService

PASSWORD = SecretStr("SecurePassword@123")


def create_test_user() -> UUID:
    email = f"{uuid4().hex}@example.com"

    with SessionLocal() as db:
        user = AuthService(db).register_user(
            UserRegisterRequest(
                email=email,
                full_name="Feedback API Test",
                password=PASSWORD,
            )
        )
        return user.id


def auth_headers(user_id: UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def create_test_conversation(user_id: UUID) -> UUID:
    with SessionLocal() as db:
        conversation = Conversation(
            user_id=user_id,
            title="Feedback Integration Test",
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
        return conversation.id


def create_test_message(
    conversation_id: UUID,
    *,
    role: str = "assistant",
) -> UUID:
    with SessionLocal() as db:
        message = Message(
            conversation_id=conversation_id,
            sequence_number=1,
            role=role,
            content="Test assistant response.",
            citations=[],
        )
        db.add(message)
        db.commit()
        db.refresh(message)
        return message.id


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


def test_user_submits_retrieves_and_updates_feedback() -> None:
    user_id = create_test_user()
    conversation_id = create_test_conversation(user_id)
    message_id = create_test_message(conversation_id)

    feedback_url = (
        f"/api/v1/conversations/{conversation_id}"
        f"/messages/{message_id}/feedback"
    )

    try:
        with TestClient(app) as client:
            submit_response = client.post(
                feedback_url,
                json={
                    "rating": "positive",
                    "comment": "Very helpful answer.",
                },
                headers=auth_headers(user_id),
            )

            assert submit_response.status_code == 201
            submitted = submit_response.json()

            assert submitted["message_id"] == str(message_id)
            assert submitted["rating"] == "positive"
            assert submitted["comment"] == "Very helpful answer."

            retrieve_response = client.get(
                feedback_url,
                headers=auth_headers(user_id),
            )

            assert retrieve_response.status_code == 200
            assert retrieve_response.json()["rating"] == "positive"

            update_response = client.post(
                feedback_url,
                json={
                    "rating": "negative",
                    "comment": "The answer needs improvement.",
                },
                headers=auth_headers(user_id),
            )

            assert update_response.status_code == 201
            updated = update_response.json()

            assert updated["id"] == submitted["id"]
            assert updated["rating"] == "negative"
            assert updated["comment"] == "The answer needs improvement."

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id],
        )


def test_user_cannot_access_another_users_message_feedback() -> None:
    first_user_id = create_test_user()
    second_user_id = create_test_user()
    conversation_id = create_test_conversation(first_user_id)
    message_id = create_test_message(conversation_id)

    feedback_url = (
        f"/api/v1/conversations/{conversation_id}"
        f"/messages/{message_id}/feedback"
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                feedback_url,
                json={"rating": "positive"},
                headers=auth_headers(second_user_id),
            )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            user_ids=[first_user_id, second_user_id],
            conversation_ids=[conversation_id],
        )


def test_feedback_is_rejected_for_user_messages() -> None:
    user_id = create_test_user()
    conversation_id = create_test_conversation(user_id)
    message_id = create_test_message(
        conversation_id,
        role="user",
    )

    feedback_url = (
        f"/api/v1/conversations/{conversation_id}"
        f"/messages/{message_id}/feedback"
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                feedback_url,
                json={"rating": "positive"},
                headers=auth_headers(user_id),
            )

        assert response.status_code == 422

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id],
        )


def test_feedback_requires_authentication() -> None:
    feedback_url = (
        f"/api/v1/conversations/{uuid4()}"
        f"/messages/{uuid4()}/feedback"
    )

    with TestClient(app) as client:
        response = client.post(
            feedback_url,
            json={"rating": "positive"},
        )

    assert response.status_code == 401


def test_feedback_rejects_invalid_rating() -> None:
    user_id = create_test_user()
    conversation_id = create_test_conversation(user_id)
    message_id = create_test_message(conversation_id)

    feedback_url = (
        f"/api/v1/conversations/{conversation_id}"
        f"/messages/{message_id}/feedback"
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                feedback_url,
                json={"rating": "neutral"},
                headers=auth_headers(user_id),
            )

        assert response.status_code == 422

    finally:
        cleanup_test_data(
            user_ids=[user_id],
            conversation_ids=[conversation_id],
        )


