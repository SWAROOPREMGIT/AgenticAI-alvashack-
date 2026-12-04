"""Password hashing, JWT access tokens, and role-checked dependencies."""

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.db.session import get_db
from app.models.user import User

_PASSWORD_ALGORITHM = "pbkdf2_sha256"
_SALT_BYTES = 16

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random salt."""
    if not password:
        raise ValueError("Password must not be empty.")
    iterations = settings.password_iterations
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "$".join(
        (
            _PASSWORD_ALGORITHM,
            str(iterations),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        )
    )


def verify_password(password: str, encoded: str) -> bool:
    """Verify a password against a stored hash without leaking timing."""
    try:
        algorithm, iterations, salt_b64, digest_b64 = encoded.split("$")
        if algorithm != _PASSWORD_ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, expected)


def create_access_token(subject: str, role: str) -> tuple[str, int]:
    """Create a signed access token and return it with its lifetime in seconds."""
    expires_in = settings.access_token_expire_minutes * 60
    issued_at = datetime.now(UTC)
    payload = {
        "sub": subject,
        "role": role,
        "purpose": "access",
        "iat": issued_at,
        "exp": issued_at + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def create_mfa_token(subject: str) -> tuple[str, int]:
    """Create a short-lived token that proves a password but grants no access."""
    expires_in = settings.mfa_token_expire_minutes * 60
    issued_at = datetime.now(UTC)
    payload = {
        "sub": subject,
        "purpose": "mfa",
        "iat": issued_at,
        "exp": issued_at + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def _decode_token(token: str, *, expected_purpose: str, expired_message: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "purpose"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            expired_message,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "The token is invalid.",
        ) from exc
    if payload.get("purpose") != expected_purpose:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "The token is invalid.",
        )
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an access token, raising a 401 error when invalid."""
    return _decode_token(
        token,
        expected_purpose="access",
        expired_message="The access token has expired.",
    )


def decode_mfa_token(token: str) -> dict[str, Any]:
    """Decode a short-lived MFA challenge token."""
    return _decode_token(
        token,
        expected_purpose="mfa",
        expired_message="The two-factor challenge has expired. Sign in again.",
    )


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve the authenticated, active user for a request."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "Authentication is required.",
        )
    payload = decode_access_token(credentials.credentials)
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "The account is not available.",
        )
    if user.role != payload.get("role"):
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "unauthorized",
            "The access token no longer matches the account.",
        )
    request.state.current_user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*allowed: str) -> Any:
    """Return a dependency that allows only the listed roles."""

    def dependency(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise ApiError(
                status.HTTP_403_FORBIDDEN,
                "forbidden",
                "You do not have permission to perform this action.",
            )
        return user

    return dependency
