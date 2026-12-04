"""Authentication request and response models."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials for the JSON login endpoint."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UserProfile(BaseModel):
    """The signed-in user."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    role: str
    is_active: bool


class LoginResponse(BaseModel):
    """Access token plus the user it belongs to."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfile
