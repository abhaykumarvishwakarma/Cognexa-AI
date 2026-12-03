from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class UserRegisterRequest(BaseModel):
    """Schema for user registration."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: SecretStr = Field(min_length=12, max_length=128)


class UserLoginRequest(BaseModel):
    """Schema for user login."""

    email: EmailStr
    password: SecretStr


class UserResponse(BaseModel):
    """Public user information returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_verified: bool


class TokenResponse(BaseModel):
    """Response containing an access token."""

    access_token: str
    token_type: str = "bearer"


class ChangePasswordRequest(BaseModel):
    """Request to change the authenticated user's password."""

    current_password: SecretStr
    new_password: SecretStr = Field(min_length=12, max_length=128)
    