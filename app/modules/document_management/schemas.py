
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.document import DocumentPermissionLevel, DocumentStatus


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_filename: str
    content_type: str
    file_size: int
    checksum: str
    title: str | None
    description: str | None
    status: DocumentStatus
    uploaded_by: UUID
    created_at: datetime
    updated_at: datetime


class DocumentUploadMetadata(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None


class DocumentPermissionRequest(BaseModel):
    user_id: UUID
    permission: DocumentPermissionLevel


class DocumentPermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    user_id: UUID
    permission: DocumentPermissionLevel
    granted_by: UUID
    created_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    limit: int
    offset: int
