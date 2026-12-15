from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.db.models.feedback import MessageFeedback
from app.db.models.message import Message
from app.db.models.user import User
from app.modules.feedback.service import (
    FeedbackNotFoundError,
    FeedbackService,
    InvalidFeedbackMessageError,
)


def create_user() -> User:
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


def create_message(role: str = "assistant") -> Message:
    message = MagicMock(spec=Message)
    message.id = uuid4()
    message.role = role
    return message


def test_submit_feedback_creates_new_feedback() -> None:
    user = create_user()
    message = create_message()

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = message
        repository.get_by_message_id.return_value = None

        db = MagicMock()
        service = FeedbackService(db)

        feedback = service.submit_feedback(
            conversation_id=uuid4(),
            message_id=message.id,
            current_user=user,
            rating="positive",
            comment="Very helpful.",
        )

    assert feedback.message_id == message.id
    assert feedback.rating == "positive"
    assert feedback.comment == "Very helpful."

    repository.create.assert_called_once_with(feedback)
    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(feedback)


def test_submit_feedback_updates_existing_feedback() -> None:
    user = create_user()
    message = create_message()

    existing_feedback = MagicMock(spec=MessageFeedback)
    existing_feedback.message_id = message.id

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = message
        repository.get_by_message_id.return_value = existing_feedback

        db = MagicMock()
        service = FeedbackService(db)

        feedback = service.submit_feedback(
            conversation_id=uuid4(),
            message_id=message.id,
            current_user=user,
            rating="negative",
            comment="Needs improvement.",
        )

    assert feedback is existing_feedback

    repository.update.assert_called_once_with(
        feedback=existing_feedback,
        rating="negative",
        comment="Needs improvement.",
    )
    repository.create.assert_not_called()
    db.commit.assert_called_once()


def test_submit_feedback_rejects_unowned_message() -> None:
    user = create_user()

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = None

        db = MagicMock()
        service = FeedbackService(db)

        with pytest.raises(
            FeedbackNotFoundError,
            match="Message not found.",
        ):
            service.submit_feedback(
                conversation_id=uuid4(),
                message_id=uuid4(),
                current_user=user,
                rating="positive",
            )

        repository.get_by_message_id.assert_not_called()
        repository.create.assert_not_called()
        db.commit.assert_not_called()


def test_submit_feedback_rejects_user_message() -> None:
    user = create_user()
    message = create_message(role="user")

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = message

        db = MagicMock()
        service = FeedbackService(db)

        with pytest.raises(
            InvalidFeedbackMessageError,
            match="Feedback can only be submitted for assistant messages.",
        ):
            service.submit_feedback(
                conversation_id=uuid4(),
                message_id=message.id,
                current_user=user,
                rating="positive",
            )

        repository.get_by_message_id.assert_not_called()
        db.commit.assert_not_called()


def test_get_feedback_returns_existing_feedback() -> None:
    user = create_user()
    message = create_message()
    feedback = MagicMock(spec=MessageFeedback)

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = message
        repository.get_by_message_id.return_value = feedback

        service = FeedbackService(MagicMock())

        result = service.get_feedback(
            conversation_id=uuid4(),
            message_id=message.id,
            current_user=user,
        )

    assert result is feedback


def test_get_feedback_raises_when_feedback_does_not_exist() -> None:
    user = create_user()
    message = create_message()

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = message
        repository.get_by_message_id.return_value = None

        service = FeedbackService(MagicMock())

        with pytest.raises(
            FeedbackNotFoundError,
            match="Feedback not found.",
        ):
            service.get_feedback(
                conversation_id=uuid4(),
                message_id=message.id,
                current_user=user,
            )


def test_submit_feedback_rolls_back_on_database_failure() -> None:
    user = create_user()
    message = create_message()

    with patch(
        "app.modules.feedback.service.FeedbackRepository"
    ) as repository_class:
        repository = repository_class.return_value
        repository.get_owned_message.return_value = message
        repository.get_by_message_id.return_value = None

        db = MagicMock()
        db.commit.side_effect = SQLAlchemyError("Database failure")

        service = FeedbackService(db)

        with pytest.raises(
            SQLAlchemyError,
            match="Database failure",
        ):
            service.submit_feedback(
                conversation_id=uuid4(),
                message_id=message.id,
                current_user=user,
                rating="positive",
            )

        db.rollback.assert_called_once()
        db.refresh.assert_not_called()

