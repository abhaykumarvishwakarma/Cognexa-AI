from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    """Request schema for creating a conversation."""

    title: str | None = Field(default=None, max_length=200)


class ConversationResponse(BaseModel):
    """Response schema for conversation metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    """Request schema for sending a message."""

    content: str = Field(min_length=1, max_length=4000)


class MessageResponse(BaseModel):
    """Response schema for a conversation message."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: str
    content: str
    citations: list[dict[str, Any]]
    created_at: datetime


class ConversationDetailResponse(ConversationResponse):
    """Response schema containing conversation messages."""

    messages: list[MessageResponse]


class ConversationListResponse(BaseModel):
    """Paginated conversation list response."""

    items: list[ConversationResponse]
    total: int
    limit: int
    offset: int


class MessageListResponse(BaseModel):
    """Paginated message list response."""

    items: list[MessageResponse]
    total: int
    limit: int
    offset: int


class MessageExchangeResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse


