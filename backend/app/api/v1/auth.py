"""Authentication endpoints, including TOTP two-factor enrollment and challenge."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import (
    CurrentUser,
    create_access_token,
    create_mfa_token,
    decode_mfa_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ConfirmRequest,
    ConfirmResponse,
    DisableRequest,
    EnrollRequest,
    EnrollResponse,
    LoginRequest,
    LoginResponse,
    TwoFactorStatus,
    UserProfile,
    VerifyRequest,
)
from app.services import audit, two_factor

router = APIRouter(prefix="/auth", tags=["auth"])

#: Verified against when the email is unknown so response time does not reveal
#: whether an account exists.
_DUMMY_PASSWORD_HASH = hash_password("not-a-real-password")


def _session_response(user: User) -> LoginResponse:
    """Return a completed login response with an access token."""
    token, expires_in = create_access_token(user.id, user.role)
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserProfile.model_validate(user),
    )


def _challenge_response(user: User) -> LoginResponse:
    """Return a challenge response that grants no access yet."""
    mfa_token, _ = create_mfa_token(user.id)
    return LoginResponse(
        mfa_required=True,
        mfa_token=mfa_token,
        enrollment_required=not user.two_factor_active,
        user=UserProfile.model_validate(user),
    )


def _resolve_mfa_user(db: Session, mfa_token: str) -> User:
    """Resolve the account behind a valid MFA challenge token."""
    payload = decode_mfa_token(mfa_token)
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "The account is not available.",
        )
    return user


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> LoginResponse:
    """Exchange valid credentials for an access token or a two-factor challenge."""
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if user is None:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "Email or password is incorrect.",
        )
    if not user.is_active or not verify_password(payload.password, user.password_hash):
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "Email or password is incorrect.",
        )

    if user.two_factor_required or user.two_factor_active:
        return _challenge_response(user)
    return _session_response(user)


@router.get("/me", response_model=UserProfile)
def read_current_user(user: CurrentUser) -> UserProfile:
    """Return the signed-in user's profile and role."""
    return UserProfile.model_validate(user)


@router.get("/2fa/status", response_model=TwoFactorStatus)
def two_factor_status(user: CurrentUser) -> TwoFactorStatus:
    """Return the current account's two-factor state."""
    return TwoFactorStatus(
        enabled=user.two_factor_active,
        required=user.two_factor_required,
        confirmed_at=user.totp_confirmed_at,
    )


@router.post("/2fa/enroll", response_model=EnrollResponse)
def enroll_two_factor(
    payload: EnrollRequest,
    db: Annotated[Session, Depends(get_db)],
) -> EnrollResponse:
    """Create a pending TOTP secret and return QR enrollment material."""
    user = _resolve_mfa_user(db, payload.mfa_token)
    if user.two_factor_active:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "conflict",
            "Two-factor authentication is already enabled.",
        )

    secret = two_factor.generate_secret()
    user.totp_secret_encrypted = two_factor.encrypt_secret(secret)
    user.totp_enabled = False
    user.totp_confirmed_at = None
    db.commit()

    uri = two_factor.provisioning_uri(secret, user.email)
    return EnrollResponse(
        secret=secret,
        otpauth_uri=uri,
        qr_data_uri=two_factor.qr_png_data_uri(uri),
    )


@router.post("/2fa/confirm", response_model=ConfirmResponse)
def confirm_two_factor(
    payload: ConfirmRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ConfirmResponse:
    """Confirm enrollment and return one-time recovery codes plus a session."""
    user = _resolve_mfa_user(db, payload.mfa_token)
    if user.two_factor_active:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "conflict",
            "Two-factor authentication is already enabled.",
        )

    try:
        recovery_codes = two_factor.confirm_enrollment(user, payload.code)
    except ApiError as exc:
        if exc.code == "invalid_code":
            # Persist the failure counter and any resulting lockout.
            db.commit()
        raise
    audit.record(
        db,
        actor=user,
        entity_type="user",
        entity_id=user.id,
        action="two_factor_enrolled",
        after=user.two_factor_snapshot(),
    )
    db.commit()

    session = _session_response(user)
    return ConfirmResponse(
        **session.model_dump(),
        recovery_codes=recovery_codes,
    )


@router.post("/2fa/verify", response_model=LoginResponse)
def verify_two_factor(
    payload: VerifyRequest,
    db: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    """Exchange a challenge token and a valid code for an access token."""
    user = _resolve_mfa_user(db, payload.mfa_token)
    if not user.two_factor_active:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "conflict",
            "Two-factor authentication is not enabled for this account.",
        )

    if not two_factor.verify_challenge(user, payload.code):
        db.commit()
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_code",
            "The verification code is invalid.",
        )

    db.commit()
    return _session_response(user)


@router.post("/2fa/disable", response_model=TwoFactorStatus)
def disable_two_factor(
    payload: DisableRequest,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> TwoFactorStatus:
    """Disable two-factor authentication after password and code re-checks."""
    if not verify_password(payload.password, user.password_hash):
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "The password is incorrect.",
        )
    if not user.two_factor_active:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "conflict",
            "Two-factor authentication is not enabled.",
        )

    if not two_factor.verify_challenge(user, payload.code):
        db.commit()
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_code",
            "The verification code is invalid.",
        )

    before = user.two_factor_snapshot()
    two_factor.reset_user(user)
    audit.record(
        db,
        actor=user,
        entity_type="user",
        entity_id=user.id,
        action="two_factor_disabled",
        before=before,
        after=user.two_factor_snapshot(),
    )
    db.commit()
    return TwoFactorStatus(
        enabled=user.two_factor_active,
        required=user.two_factor_required,
        confirmed_at=user.totp_confirmed_at,
    )
