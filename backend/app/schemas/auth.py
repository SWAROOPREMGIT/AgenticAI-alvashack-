"""Authentication and two-factor request and response models."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.time import UtcTimestamp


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
    """Either an access token or a two-factor challenge.

    When ``mfa_required`` is true the client must complete enrollment or
    verification and exchange the short-lived ``mfa_token`` for an access token.
    """

    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    user: UserProfile | None = None
    mfa_required: bool = False
    mfa_token: str | None = None
    enrollment_required: bool = False


class TwoFactorStatus(BaseModel):
    """Current two-factor state for the signed-in account."""

    enabled: bool
    required: bool
    confirmed_at: UtcTimestamp | None = None


class EnrollRequest(BaseModel):
    """Begin enrollment using the short-lived challenge token."""

    mfa_token: str = Field(min_length=1)


class EnrollResponse(BaseModel):
    """One-time enrollment material for an authenticator app."""

    secret: str
    otpauth_uri: str
    qr_data_uri: str


class ConfirmRequest(BaseModel):
    """Confirm enrollment with the first code from the authenticator app."""

    mfa_token: str = Field(min_length=1)
    code: str = Field(min_length=6, max_length=20)


class ConfirmResponse(LoginResponse):
    """Access token plus one-time recovery codes shown after enrollment."""

    recovery_codes: list[str] = []


class VerifyRequest(BaseModel):
    """Complete a two-factor challenge."""

    mfa_token: str = Field(min_length=1)
    code: str = Field(min_length=6, max_length=20)


class DisableRequest(BaseModel):
    """Disable two-factor authentication after re-authenticating."""

    password: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=6, max_length=20)
