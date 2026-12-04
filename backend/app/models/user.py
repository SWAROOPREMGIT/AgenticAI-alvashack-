"""Staff accounts and authentication data."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.ids import new_id
from app.core.time import UtcDateTime, utcnow
from app.db.base import Base


class User(Base):
    """A staff account able to sign in and act on suggestions."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'coordinator', 'counselor', 'teacher')",
            name="ck_users_role",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("usr"))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    # --- Two-factor authentication -------------------------------------
    # The TOTP shared secret is encrypted at rest with a key derived from
    # SECRET_KEY. It is never returned after enrollment.
    totp_secret_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    totp_confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # Highest TOTP time step already accepted, used to reject replayed codes.
    totp_last_used_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    totp_failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    totp_locked_until: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # Whether this account must complete 2FA before receiving an access token.
    two_factor_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # SHA-256 hashes of one-time recovery codes. Plaintext is shown once.
    recovery_code_hashes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    @property
    def two_factor_active(self) -> bool:
        """Return True when a confirmed TOTP device is attached to the account."""
        return bool(self.totp_enabled and self.totp_secret_encrypted)

    def two_factor_snapshot(self) -> dict[str, Any]:
        """Return the non-secret 2FA state used in audit snapshots."""
        return {
            "two_factor_required": self.two_factor_required,
            "totp_enabled": self.totp_enabled,
            "recovery_codes_remaining": len(self.recovery_code_hashes or []),
        }
