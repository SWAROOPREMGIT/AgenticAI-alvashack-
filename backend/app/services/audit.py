"""Append-only audit writes."""

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditEvent
from app.models.user import User

SYSTEM_ACTOR_NAME = "system"
SYSTEM_ACTOR_ROLE = "system"


def record(
    db: Session,
    *,
    actor: User | None,
    entity_type: str,
    entity_id: str,
    action: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditEvent:
    """Stage one audit event on the session.

    The caller commits. Nothing in the application updates or deletes an
    existing event.
    """
    event = AuditEvent(
        actor_id=actor.id if actor else None,
        actor_name=actor.name if actor else SYSTEM_ACTOR_NAME,
        actor_role=actor.role if actor else SYSTEM_ACTOR_ROLE,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        before=before,
        after=after,
    )
    db.add(event)
    return event


def snapshot_status(status: str) -> dict[str, str]:
    """Return the minimal before/after snapshot used by status transitions."""
    return {"status": status}
