import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.conversation import Conversation
from app.db.models.message import Message


class ConversationRepository:
    """Database operations for conversations and messages."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, conversation: Conversation) -> Conversation:
        """Add a conversation to the current transaction."""
        self.db.add(conversation)
        self.db.flush()
        return conversation

    def get_owned_by_id(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Conversation | None:
        """Retrieve a conversation only if it belongs to the given user."""
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        return self.db.scalar(statement)

    def list_by_user(
        self,
        user_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Conversation]:
        """Retrieve a user's conversations with pagination."""
        statement = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(
                Conversation.updated_at.desc(),
                Conversation.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
        return list(self.db.scalars(statement).all())

    def count_by_user(self, user_id: uuid.UUID) -> int:
        """Count conversations belonging to a user."""
        statement = select(func.count(Conversation.id)).where(
            Conversation.user_id == user_id,
        )
        return self.db.scalar(statement) or 0

    def add_message(self, message: Message) -> Message:
        """Add a message to the current transaction."""
        self.db.add(message)
        self.db.flush()
        return message

    def list_messages(
        self,
        conversation_id: uuid.UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Message]:
        """Retrieve conversation messages in deterministic order."""
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_number.asc())
            .offset(offset)
            .limit(limit)
        )
        return list(self.db.scalars(statement).all())

    def list_recent_messages(
        self,
        conversation_id: uuid.UUID,
        limit: int = 10,
    ) -> list[Message]:
        """Return the latest messages in chronological order."""

        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_number.desc())
            .limit(limit)
        )

        messages = list(self.db.scalars(statement).all())

        return list(reversed(messages))

    def count_messages(self, conversation_id: uuid.UUID) -> int:
        """Count messages in a conversation."""
        statement = select(func.count(Message.id)).where(
            Message.conversation_id == conversation_id,
        )
        return self.db.scalar(statement) or 0

    def delete(self, conversation: Conversation) -> None:
        """Delete a conversation from the current transaction."""
        self.db.delete(conversation)
        self.db.flush()

    def get_next_sequence_number(
        self,
        conversation_id: uuid.UUID,
    ) -> int:
        """Lock a conversation and return its next message sequence number."""

        lock_statement = (
            select(Conversation.id)
            .where(Conversation.id == conversation_id)
            .with_for_update()
        )
        self.db.execute(lock_statement)

        statement = select(
            func.coalesce(func.max(Message.sequence_number), 0) + 1
        ).where(Message.conversation_id == conversation_id)

        return self.db.scalar(statement) or 1


