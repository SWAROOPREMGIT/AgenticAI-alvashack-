"""TOTP two-factor authentication helpers.

The shared secret is generated with PyOTP, shown once as a QR code, and stored
encrypted with a key derived from ``SECRET_KEY``. Verification enforces a
single-use window so a captured code cannot be replayed, and repeated failures
lock the account for a short period.

This module never sends the secret or recovery codes to any external service.
"""

import base64
import hashlib
import hmac
import io
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import pyotp
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from fastapi import status

from app.core.config import settings
from app.core.errors import ApiError
from app.core.time import utcnow
from app.models.user import User

#: TOTP period and accepted clock drift, in seconds and steps.
TOTP_INTERVAL_SECONDS = 30
TOTP_VALID_WINDOW = 1

_RECOVERY_CODE_BYTES = 5


@lru_cache
def _fernet() -> Fernet:
    """Return the Fernet instance used to encrypt TOTP secrets at rest."""
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(secret: str) -> str:
    """Encrypt a TOTP secret for storage."""
    return _fernet().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_secret(encrypted: str) -> str:
    """Decrypt a stored TOTP secret."""
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("ascii")
    except (InvalidToken, ValueError) as exc:
        raise ApiError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal_error",
            "The stored two-factor secret could not be read.",
        ) from exc


def generate_secret() -> str:
    """Generate a new base32 TOTP secret."""
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    """Return the ``otpauth://`` URI consumed by authenticator apps."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=settings.totp_issuer)


def qr_png_data_uri(uri: str) -> str:
    """Render an ``otpauth://`` URI as a PNG data URI for the enrollment screen."""
    image = qrcode.make(uri)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def hash_recovery_code(code: str) -> str:
    """Return the stored hash for a recovery code."""
    normalized = code.strip().lower().replace(" ", "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def generate_recovery_codes(count: int | None = None) -> tuple[list[str], list[str]]:
    """Return new plaintext recovery codes and their hashes.

    Codes are shown to the user once and only the hashes are stored.
    """
    total = count if count is not None else settings.recovery_code_count
    plaintext: list[str] = []
    for _ in range(total):
        raw = secrets.token_hex(_RECOVERY_CODE_BYTES)
        plaintext.append(f"{raw[:5]}-{raw[5:]}")
    return plaintext, [hash_recovery_code(code) for code in plaintext]


def _current_step() -> int:
    return int(datetime.now(UTC).timestamp()) // TOTP_INTERVAL_SECONDS


def _matched_step(secret: str, code: str) -> int | None:
    """Return the time step a code belongs to, or None when it does not match."""
    cleaned = code.strip().replace(" ", "")
    if len(cleaned) != 6 or not cleaned.isdigit():
        return None
    totp = pyotp.TOTP(secret, interval=TOTP_INTERVAL_SECONDS)
    current = _current_step()
    for offset in range(-TOTP_VALID_WINDOW, TOTP_VALID_WINDOW + 1):
        step = current + offset
        moment = datetime.fromtimestamp(step * TOTP_INTERVAL_SECONDS, UTC)
        expected = totp.at(moment)
        if hmac.compare_digest(expected, cleaned):
            return step
    return None


def is_locked(user: User) -> bool:
    """Return True while the account is temporarily locked after failures."""
    return user.totp_locked_until is not None and user.totp_locked_until > utcnow()


def ensure_not_locked(user: User) -> None:
    """Raise a 429 error while the account is locked."""
    if is_locked(user):
        raise ApiError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "too_many_attempts",
            "Too many invalid codes. Try again later.",
        )


def register_failure(user: User) -> None:
    """Count a failed attempt and lock the account when the limit is reached."""
    user.totp_failed_attempts += 1
    if user.totp_failed_attempts >= settings.totp_max_failed_attempts:
        user.totp_locked_until = utcnow() + timedelta(minutes=settings.totp_lockout_minutes)
        user.totp_failed_attempts = 0


def clear_failures(user: User) -> None:
    """Reset the failure counter and any active lock."""
    user.totp_failed_attempts = 0
    user.totp_locked_until = None


def verify_code(user: User, code: str) -> bool:
    """Verify a TOTP code and reject replays of an already-used step."""
    if not user.totp_enabled or not user.totp_secret_encrypted:
        return False
    ensure_not_locked(user)

    step = _matched_step(decrypt_secret(user.totp_secret_encrypted), code)
    if step is None:
        register_failure(user)
        return False
    if user.totp_last_used_step is not None and step <= user.totp_last_used_step:
        register_failure(user)
        return False

    user.totp_last_used_step = step
    clear_failures(user)
    return True


def verify_recovery_code(user: User, code: str) -> bool:
    """Consume a one-time recovery code."""
    ensure_not_locked(user)
    hashes = list(user.recovery_code_hashes or [])
    candidate = hash_recovery_code(code)
    for stored in hashes:
        if hmac.compare_digest(stored, candidate):
            hashes.remove(stored)
            user.recovery_code_hashes = hashes
            clear_failures(user)
            return True
    register_failure(user)
    return False


def verify_challenge(user: User, code: str) -> bool:
    """Verify either a TOTP code or a recovery code."""
    cleaned = code.strip().replace(" ", "")
    if cleaned.isdigit() and len(cleaned) == 6:
        return verify_code(user, cleaned)
    return verify_recovery_code(user, cleaned)


def confirm_enrollment(user: User, code: str) -> list[str]:
    """Enable 2FA after checking the first code and return recovery codes.

    Raises ``ApiError`` when the code is invalid. The caller commits the user
    row and the audit event together.
    """
    ensure_not_locked(user)
    if not user.totp_secret_encrypted:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "conflict",
            "Start enrollment before confirming a code.",
        )

    step = _matched_step(decrypt_secret(user.totp_secret_encrypted), code)
    if step is None:
        register_failure(user)
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_code",
            "The verification code is invalid.",
        )

    user.totp_enabled = True
    user.totp_confirmed_at = utcnow()
    user.totp_last_used_step = step
    clear_failures(user)
    plaintext, hashes = generate_recovery_codes()
    user.recovery_code_hashes = hashes
    return plaintext


def reset_user(user: User) -> None:
    """Remove every 2FA artifact from an account.

    ``two_factor_required`` is left unchanged so an administrator can reset a
    device without silently weakening the policy.
    """
    user.totp_secret_encrypted = None
    user.totp_enabled = False
    user.totp_confirmed_at = None
    user.totp_last_used_step = None
    user.totp_failed_attempts = 0
    user.totp_locked_until = None
    user.recovery_code_hashes = []
