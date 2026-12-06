from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.user import User
from app.db.repositories.conversation_repository import ConversationRepository
from app.modules.generation.schemas import CitationValidationResult
from app.modules.generation.service import GenerationService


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

    def send_message(
        self,
        *,
        conversation_id: UUID,
        current_user: User,
        content: str,
    ) -> tuple[Message, Message]:
        """Generate and persist a user-assistant message exchange."""

        normalized_content = content.strip()

        if not normalized_content:
            raise ValueError("Message content cannot be empty.")

        if len(normalized_content) > 4000:
            raise ValueError("Message content cannot exceed 4000 characters.")

        conversation = self.get_conversation(
            conversation_id=conversation_id,
            current_user=current_user,
        )

        try:
            # Load the latest 10 messages in chronological order.
            recent_messages = self.repository.list_recent_messages(
                conversation_id=conversation.id,
                limit=10,
            )

            history = [
                (message.role, message.content)
                for message in recent_messages
            ]

            # Generate using fresh authorized document retrieval.
            generation_service = GenerationService(self.db)

            result: CitationValidationResult = generation_service.generate(
                user=current_user,
                question=normalized_content,
                history=history,
            )

            if not result.is_valid:
                raise ValueError(
                    "Generated answer contains invalid citations."
                )

            next_sequence = self.repository.get_next_sequence_number(
                conversation.id,
            )

            # Prepare both messages before committing.
            user_message = Message(
                conversation_id=conversation.id,
                sequence_number=next_sequence,
                role="user",
                content=normalized_content,
                citations=[],
            )

            assistant_message = Message(
                conversation_id=conversation.id,
                sequence_number=next_sequence + 1,
                role="assistant",
                content=result.answer,
                citations=[
                    citation.model_dump()
                    for citation in result.citations
                ],
            )

            self.repository.add_message(user_message)
            self.repository.add_message(assistant_message)

            # Update parent timestamp when a new exchange is added.
            conversation.updated_at = func.now()

            self.db.commit()

            self.db.refresh(user_message)
            self.db.refresh(assistant_message)

            return user_message, assistant_message

        except SQLAlchemyError:
            self.db.rollback()
            raise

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


