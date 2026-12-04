"""User administration models."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.roles import Role
from app.core.time import UtcTimestamp


class UserRead(BaseModel):
    """A staff account as returned by the admin endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    role: str
    is_active: bool
    two_factor_required: bool
    totp_enabled: bool
    created_at: UtcTimestamp


class UserCreate(BaseModel):
    """Fields accepted when an administrator creates an account."""

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    role: Role
    two_factor_required: bool = False


class UserUpdate(BaseModel):
    """Fields an administrator may change on an account."""

    role: Role | None = None
    is_active: bool | None = None
    two_factor_required: bool | None = None


class TwoFactorResetResponse(BaseModel):
    """Result of an administrator clearing a user's 2FA device."""

    user_id: str
    totp_enabled: bool
    two_factor_required: bool
