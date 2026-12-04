"""Suggestions and the parent message drafts linked to them."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.ids import new_id
from app.core.time import UtcDateTime, utcnow
from app.db.base import Base
from app.models.user import User

SUGGESTION_TYPES = (
    "attendance_warning",
    "substitution",
    "resource_clash",
    "parent_message",
    "parent_query_triage",
    "digest_item",
)

SUGGESTION_STATUSES = ("pending", "approved", "edited", "rejected", "executed")


class Suggestion(Base):
    """A proposed action that requires an explicit human decision."""

    __tablename__ = "suggestions"
    __table_args__ = (
        CheckConstraint(
            "type IN ('attendance_warning', 'substitution', 'resource_clash', "
            "'parent_message', 'parent_query_triage', 'digest_item')",
            name="ck_suggestions_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'edited', 'rejected', 'executed')",
            name="ck_suggestions_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("sug"))
    type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending", index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    explanation: Mapped[str] = mapped_column(String(2000), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    original_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    edited_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    assigned_to_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("users.id"), nullable=True, index=True
    )
    created_by_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, index=True
    )
    decided_by_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    message_drafts: Mapped[list["MessageDraft"]] = relationship(
        back_populates="suggestion", cascade="all, delete-orphan"
    )
    assigned_to: Mapped["User | None"] = relationship(foreign_keys=[assigned_to_id])
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])
    decided_by: Mapped["User | None"] = relationship(foreign_keys=[decided_by_id])


class MessageDraft(Base):
    """A parent message draft waiting for review or the mock send channel."""

    __tablename__ = "message_drafts"
    __table_args__ = (
        CheckConstraint("language IN ('en', 'kn', 'hi')", name="ck_draft_language"),
        CheckConstraint(
            "send_status IN ('draft', 'approved', 'sent')", name="ck_draft_send_status"
        ),
        CheckConstraint(
            "translation_review_status IN ('unreviewed', 'reviewed')",
            name="ck_draft_translation_review",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("drf"))
    suggestion_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("suggestions.id"), nullable=False, index=True
    )
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(String(4000), nullable=False)
    redaction_applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    send_status: Mapped[str] = mapped_column(String(10), nullable=False, default="draft")
    translation_review_status: Mapped[str] = mapped_column(
        String(15), nullable=False, default="unreviewed"
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    suggestion: Mapped[Suggestion] = relationship(back_populates="message_drafts")
