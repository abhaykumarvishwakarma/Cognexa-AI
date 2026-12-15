from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FeedbackCreate(BaseModel):
    """Request schema for submitting message feedback."""

    rating: Literal["positive", "negative"]
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    """Response schema for message feedback."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    message_id: UUID
    rating: str
    comment: str | None
    created_at: datetime
    updated_at: datetime
