"""Execution records for the mock send channel."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.ids import new_id
from app.core.time import UtcDateTime, utcnow
from app.db.base import Base


class ExecutionRecord(Base):
    """Proof that approved content was handed to the mock channel."""

    __tablename__ = "executions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("exe"))
    suggestion_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("suggestions.id"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False, default="mock")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
