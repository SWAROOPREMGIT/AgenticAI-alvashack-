"""Mock send channel for outbound messages.

Records messages locally; performs no real email/SMS/WhatsApp delivery.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


@dataclass
class SentMessage:
    id: str
    channel: str
    recipient_ref: str | None
    subject: str | None
    body: str
    language: str | None
    metadata: dict[str, Any]
    status: str
    sent_at: str


@dataclass
class MockSendChannel:
    """In-memory mock channel.

    The backend can later persist these records; this class provides a safe
    default that never contacts external services.
    """

    name: str = "mock"
    sent_messages: list[SentMessage] = field(default_factory=list)

    def send(
        self,
        *,
        body: str,
        channel: str = "mock",
        recipient_ref: str | None = None,
        subject: str | None = None,
        language: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not body or not body.strip():
            raise ValueError("Message body is required")
        record = SentMessage(
            id=f"msg_{uuid4().hex[:12]}",
            channel=channel,
            recipient_ref=recipient_ref,
            subject=subject,
            body=body,
            language=language,
            metadata=dict(metadata or {}),
            status="recorded",
            sent_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        )
        self.sent_messages.append(record)
        return {
            "id": record.id,
            "channel": record.channel,
            "recipient_ref": record.recipient_ref,
            "subject": record.subject,
            "language": record.language,
            "status": record.status,
            "sent_at": record.sent_at,
            "metadata": record.metadata,
            "body_preview": record.body[:120],
        }

    def list_messages(self) -> list[dict[str, Any]]:
        return [
            {
                "id": m.id,
                "channel": m.channel,
                "recipient_ref": m.recipient_ref,
                "subject": m.subject,
                "language": m.language,
                "status": m.status,
                "sent_at": m.sent_at,
                "metadata": m.metadata,
            }
            for m in self.sent_messages
        ]
