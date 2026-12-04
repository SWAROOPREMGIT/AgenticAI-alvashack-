"""Authentication endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import (
    CurrentUser,
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, UserProfile

router = APIRouter(prefix="/auth", tags=["auth"])

#: Verified against when the email is unknown so response time does not reveal
#: whether an account exists.
_DUMMY_PASSWORD_HASH = hash_password("not-a-real-password")


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> LoginResponse:
    """Exchange valid credentials for a signed access token."""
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

    token, expires_in = create_access_token(user.id, user.role)
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserProfile.model_validate(user),
    )


@router.get("/me", response_model=UserProfile)
def read_current_user(user: CurrentUser) -> UserProfile:
    """Return the signed-in user's profile and role."""
    return UserProfile.model_validate(user)
