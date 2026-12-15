import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.feedback import MessageFeedback


class FeedbackRepository:
    """Database operations for message feedback."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, feedback: MessageFeedback) -> MessageFeedback:
        """Add feedback to the current transaction."""
        self.db.add(feedback)
        self.db.flush()
        return feedback

    def get_by_message_id(
        self,
        message_id: uuid.UUID,
    ) -> MessageFeedback | None:
        """Retrieve feedback associated with a message."""
        statement = select(MessageFeedback).where(
            MessageFeedback.message_id == message_id,
        )
        return self.db.scalar(statement)

    def update(
        self,
        feedback: MessageFeedback,
        rating: str,
        comment: str | None,
    ) -> MessageFeedback:
        """Update existing message feedback."""
        feedback.rating = rating
        feedback.comment = comment
        self.db.flush()
        return feedback

    def delete(self, feedback: MessageFeedback) -> None:
        """Delete feedback from the current transaction."""
        self.db.delete(feedback)
        self.db.flush()
