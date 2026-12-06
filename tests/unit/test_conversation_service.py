from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.user import User
from app.modules.conversation.service import (
    ConversationNotFoundError,
    ConversationService,
)
from app.modules.generation.schemas import (
    CitationReference,
    CitationValidationResult,
)
from app.modules.generation.service import NoEvidenceFoundError


def create_user() -> User:
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


def create_conversation(user_id: UUID) -> Conversation:
    return Conversation(
        id=uuid4(),
        user_id=user_id,
        title="Leave Policy Discussion",
    )


def create_generation_result() -> CitationValidationResult:
    return CitationValidationResult(
        answer="Employees receive annual leave. [S1]",
        citations=[
            CitationReference(
                source_id="S1",
                document_id=str(uuid4()),
                vector_id="vector-1",
                chunk_index=0,
                page_number=1,
            )
        ],
        invalid_citations=[],
        has_citations=True,
        is_valid=True,
    )


def test_send_message_persists_user_and_assistant_messages() -> None:
    user = create_user()
    conversation = create_conversation(user.id)
    result = create_generation_result()

    with patch(
        "app.modules.conversation.service.ConversationRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_by_id.return_value = conversation
        repository.list_recent_messages.return_value = []
        repository.get_next_sequence_number.return_value = 1

        db = MagicMock()
        service = ConversationService(db)

        with patch(
            "app.modules.conversation.service.GenerationService"
        ) as generation_class:
            generation_class.return_value.generate.return_value = result

            user_message, assistant_message = service.send_message(
                conversation_id=conversation.id,
                current_user=user,
                content="What is the annual leave policy?",
            )

    assert user_message.role == "user"
    assert user_message.content == "What is the annual leave policy?"
    assert user_message.citations == []

    assert assistant_message.role == "assistant"
    assert assistant_message.content == result.answer
    assert assistant_message.citations == [
        citation.model_dump() for citation in result.citations
    ]

    assert repository.add_message.call_count == 2
    assert user_message.sequence_number == 1
    assert assistant_message.sequence_number == 2       
    db.commit.assert_called_once()
    db.refresh.assert_any_call(user_message)
    db.refresh.assert_any_call(assistant_message)


def test_send_message_passes_recent_history_to_generation() -> None:
    user = create_user()
    conversation = create_conversation(user.id)

    older_message = MagicMock(spec=Message)
    older_message.role = "user"
    older_message.content = "What is annual leave?"

    newer_message = MagicMock(spec=Message)
    newer_message.role = "assistant"
    newer_message.content = "Employees receive annual leave. [S1]"

    result = create_generation_result()

    with patch(
        "app.modules.conversation.service.ConversationRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_by_id.return_value = conversation
        repository.list_recent_messages.return_value = [
            older_message,
            newer_message,
        ]

        service = ConversationService(MagicMock())

        with patch(
            "app.modules.conversation.service.GenerationService"
        ) as generation_class:
            generation_class.return_value.generate.return_value = result

            service.send_message(
                conversation_id=conversation.id,
                current_user=user,
                content="How about sick leave?",
            )

            generation_class.return_value.generate.assert_called_once_with(
                user=user,
                question="How about sick leave?",
                history=[
                    ("user", "What is annual leave?"),
                    ("assistant", "Employees receive annual leave. [S1]"),
                ],
            )


def test_send_message_rejects_conversation_not_owned_by_user() -> None:
    user = create_user()

    with patch(
        "app.modules.conversation.service.ConversationRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_by_id.return_value = None

        db = MagicMock()
        service = ConversationService(db)

        with pytest.raises(
            ConversationNotFoundError,
            match="Conversation not found.",
        ):
            service.send_message(
                conversation_id=uuid4(),
                current_user=user,
                content="What is the leave policy?",
            )

        repository.list_recent_messages.assert_not_called()
        repository.add_message.assert_not_called()
        db.commit.assert_not_called()
        db.rollback.assert_not_called()


def test_send_message_does_not_persist_when_generation_fails() -> None:
    user = create_user()
    conversation = create_conversation(user.id)

    with patch(
        "app.modules.conversation.service.ConversationRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_by_id.return_value = conversation
        repository.list_recent_messages.return_value = []

        db = MagicMock()
        service = ConversationService(db)

        with patch(
            "app.modules.conversation.service.GenerationService"
        ) as generation_class:
            generation_class.return_value.generate.side_effect = (
                NoEvidenceFoundError("No authorized evidence found.")
            )

            with pytest.raises(
                NoEvidenceFoundError,
                match="No authorized evidence found.",
            ):
                service.send_message(
                    conversation_id=conversation.id,
                    current_user=user,
                    content="What is the leave policy?",
                )

        repository.add_message.assert_not_called()
        db.commit.assert_not_called()


def test_send_message_rejects_empty_content() -> None:
    user = create_user()

    with patch(
        "app.modules.conversation.service.ConversationRepository"
    ):
        service = ConversationService(MagicMock())

        with pytest.raises(
            ValueError,
            match="Message content cannot be empty.",
        ):
            service.send_message(
                conversation_id=uuid4(),
                current_user=user,
                content="   ",
            )


def test_send_message_rolls_back_when_database_commit_fails() -> None:
    user = create_user()
    conversation = create_conversation(user.id)
    result = create_generation_result()

    with patch(
        "app.modules.conversation.service.ConversationRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_by_id.return_value = conversation
        repository.list_recent_messages.return_value = []

        db = MagicMock()
        db.commit.side_effect = SQLAlchemyError("Database failure")

        service = ConversationService(db)

        with patch(
            "app.modules.conversation.service.GenerationService"
        ) as generation_class:
            generation_class.return_value.generate.return_value = result

            with pytest.raises(
                SQLAlchemyError,
                match="Database failure",
            ):
                service.send_message(
                    conversation_id=conversation.id,
                    current_user=user,
                    content="What is the leave policy?",
                )

        assert repository.add_message.call_count == 2
        db.rollback.assert_called_once()
        db.refresh.assert_not_called()
