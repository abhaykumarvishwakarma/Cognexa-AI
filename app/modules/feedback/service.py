from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models.feedback import MessageFeedback
from app.db.models.user import User
from app.db.repositories.feedback_repository import FeedbackRepository


class FeedbackNotFoundError(Exception):
    """Raised when feedback or its associated message is not found."""


class InvalidFeedbackMessageError(Exception):
    """Raised when feedback is submitted for a non-assistant message."""


class FeedbackService:
    """Business logic for message feedback."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = FeedbackRepository(db)

    def submit_feedback(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        current_user: User,
        rating: str,
        comment: str | None = None,
    ) -> MessageFeedback:
        """Create or update feedback for an owned assistant message."""

        message = self.repository.get_owned_message(
            message_id=message_id,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        if message is None:
            raise FeedbackNotFoundError("Message not found.")

        if message.role != "assistant":
            raise InvalidFeedbackMessageError(
                "Feedback can only be submitted for assistant messages."
            )

        try:
            feedback = self.repository.get_by_message_id(message_id)

            if feedback is None:
                feedback = MessageFeedback(
                    message_id=message_id,
                    rating=rating,
                    comment=comment,
                )
                self.repository.create(feedback)
            else:
                self.repository.update(
                    feedback=feedback,
                    rating=rating,
                    comment=comment,
                )

            self.db.commit()
            self.db.refresh(feedback)

            return feedback

        except SQLAlchemyError:
            self.db.rollback()
            raise

    def get_feedback(
        self,
        *,
        conversation_id: UUID,
        message_id: UUID,
        current_user: User,
    ) -> MessageFeedback:
        """Retrieve feedback for an owned assistant message."""

        message = self.repository.get_owned_message(
            message_id=message_id,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        if message is None:
            raise FeedbackNotFoundError("Message not found.")

        if message.role != "assistant":
            raise InvalidFeedbackMessageError(
                "Feedback is only available for assistant messages."
            )

        feedback = self.repository.get_by_message_id(message_id)

        if feedback is None:
            raise FeedbackNotFoundError("Feedback not found.")

        return feedback
