"""The shared approval workflow.

Every suggestion type uses these transitions. Exactly one audit event is written
per successful transition, and invalid transitions fail without writing one.
"""

from datetime import datetime
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.roles import SuggestionStatus, can_decide
from app.core.time import utcnow
from app.models.approval import MessageDraft, Suggestion
from app.models.execution import ExecutionRecord
from app.models.user import User
from app.services import audit
from app.services.pagination import paginate


def _not_found() -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Suggestion not found.")


def get_suggestion(db: Session, suggestion_id: str) -> Suggestion:
    """Return a suggestion or raise a 404 error."""
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise _not_found()
    return suggestion


def list_suggestions(
    db: Session,
    *,
    status_filter: str | None,
    type_filter: str | None,
    assigned_to: str | None,
    created_after: datetime | None,
    created_before: datetime | None,
    page: int,
    page_size: int,
    newest_first: bool,
) -> tuple[list[Suggestion], int]:
    """Return suggestions matching the supported filters."""
    statement = select(Suggestion)
    if status_filter:
        statement = statement.where(Suggestion.status == status_filter)
    if type_filter:
        statement = statement.where(Suggestion.type == type_filter)
    if assigned_to:
        statement = statement.where(Suggestion.assigned_to_id == assigned_to)
    if created_after:
        statement = statement.where(Suggestion.created_at >= created_after)
    if created_before:
        statement = statement.where(Suggestion.created_at <= created_before)
    statement = statement.order_by(
        Suggestion.created_at.desc() if newest_first else Suggestion.created_at.asc()
    )
    return paginate(db, statement, page, page_size)


def _require_decision_rights(actor: User, suggestion: Suggestion) -> None:
    if not can_decide(actor.role, suggestion.type):
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "forbidden",
            "You do not have permission to decide this suggestion.",
        )


def _require_pending(suggestion: Suggestion) -> None:
    if suggestion.status != SuggestionStatus.PENDING:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "invalid_transition",
            f"A suggestion in state '{suggestion.status}' cannot be decided.",
        )


def approve(db: Session, suggestion: Suggestion, actor: User, note: str | None) -> Suggestion:
    """Move a pending suggestion to ``approved``."""
    _require_decision_rights(actor, suggestion)
    _require_pending(suggestion)

    before = {"status": suggestion.status}
    suggestion.status = SuggestionStatus.APPROVED
    suggestion.decided_by_id = actor.id
    suggestion.decided_at = utcnow()
    after = {"status": suggestion.status}
    if note:
        after["note"] = note

    audit.record(
        db,
        actor=actor,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="approved",
        before=before,
        after=after,
    )
    db.flush()
    return suggestion


def edit(
    db: Session,
    suggestion: Suggestion,
    actor: User,
    payload: dict[str, Any],
    note: str | None,
) -> Suggestion:
    """Move a pending suggestion to ``edited`` while preserving the original."""
    _require_decision_rights(actor, suggestion)
    _require_pending(suggestion)
    if not payload:
        raise ApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            "The edited payload must not be empty.",
        )

    before = {
        "status": suggestion.status,
        "payload": suggestion.edited_payload or suggestion.original_payload,
    }
    suggestion.status = SuggestionStatus.EDITED
    suggestion.edited_payload = payload
    suggestion.decided_by_id = actor.id
    suggestion.decided_at = utcnow()
    after = {"status": suggestion.status, "payload": payload}
    if note:
        after["note"] = note

    audit.record(
        db,
        actor=actor,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="edited",
        before=before,
        after=after,
    )
    db.flush()
    return suggestion


def reject(db: Session, suggestion: Suggestion, actor: User, reason: str | None) -> Suggestion:
    """Move a pending suggestion to ``rejected``."""
    _require_decision_rights(actor, suggestion)
    _require_pending(suggestion)

    before = {"status": suggestion.status}
    suggestion.status = SuggestionStatus.REJECTED
    suggestion.decided_by_id = actor.id
    suggestion.decided_at = utcnow()
    after = {"status": suggestion.status}
    if reason:
        after["reason"] = reason

    audit.record(
        db,
        actor=actor,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="rejected",
        before=before,
        after=after,
    )
    db.flush()
    return suggestion


def execute(
    db: Session, suggestion: Suggestion, actor: User
) -> tuple[ExecutionRecord, audit.AuditEvent]:
    """Execute an approved or edited suggestion through the mock channel."""
    _require_decision_rights(actor, suggestion)
    if suggestion.status not in (SuggestionStatus.APPROVED, SuggestionStatus.EDITED):
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "invalid_transition",
            "Only approved or edited suggestions can be executed.",
        )

    payload = suggestion.edited_payload or suggestion.original_payload
    execution = ExecutionRecord(
        suggestion_id=suggestion.id,
        channel="mock",
        payload=payload,
        created_by_id=actor.id,
    )
    db.add(execution)

    before = {"status": suggestion.status}
    suggestion.status = SuggestionStatus.EXECUTED
    suggestion.executed_at = utcnow()
    after = {"status": suggestion.status, "channel": "mock", "payload": payload}

    for draft in db.scalars(
        select(MessageDraft).where(MessageDraft.suggestion_id == suggestion.id)
    ):
        draft.send_status = "sent"

    event = audit.record(
        db,
        actor=actor,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="executed",
        before=before,
        after=after,
    )
    db.flush()
    return execution, event
