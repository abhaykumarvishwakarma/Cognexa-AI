from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.user import User
from app.db.repositories.conversation_repository import ConversationRepository


class ConversationNotFoundError(Exception):
    """Raised when a conversation does not exist or is not owned by the user."""


class ConversationService:
    """Business logic for conversation management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = ConversationRepository(db)

    def create_conversation(
        self,
        *,
        current_user: User,
        title: str | None = None,
    ) -> Conversation:
        """Create a conversation owned by the authenticated user."""

        try:
            conversation = Conversation(
                user_id=current_user.id,
                title=title.strip() if title and title.strip() else None,
            )

            self.repository.create(conversation)
            self.db.commit()
            self.db.refresh(conversation)

            return conversation

        except SQLAlchemyError:
            self.db.rollback()
            raise

    def list_conversations(
        self,
        *,
        current_user: User,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Conversation], int]:
        """List conversations belonging only to the authenticated user."""

        conversations = self.repository.list_by_user(
            user_id=current_user.id,
            limit=limit,
            offset=offset,
        )

        total = self.repository.count_by_user(current_user.id)

        return conversations, total

    def get_conversation(
        self,
        *,
        conversation_id: UUID,
        current_user: User,
    ) -> Conversation:
        """Retrieve a conversation after checking ownership."""

        conversation = self.repository.get_owned_by_id(
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        if conversation is None:
            raise ConversationNotFoundError("Conversation not found.")

        return conversation

    def list_messages(
        self,
        *,
        conversation_id: UUID,
        current_user: User,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[Message], int]:
        """List messages after verifying conversation ownership."""

        conversation = self.get_conversation(
            conversation_id=conversation_id,
            current_user=current_user,
        )

        messages = self.repository.list_messages(
            conversation_id=conversation.id,
            limit=limit,
            offset=offset,
        )

        total = self.repository.count_messages(conversation.id)

        return messages, total

    def delete_conversation(
        self,
        *,
        conversation_id: UUID,
        current_user: User,
    ) -> None:
        """Delete a conversation after verifying ownership."""

        conversation = self.get_conversation(
            conversation_id=conversation_id,
            current_user=current_user,
        )

        try:
            self.repository.delete(conversation)
            self.db.commit()

        except SQLAlchemyError:
            self.db.rollback()
            raise


