"""Approval Inbox endpoints built on the shared workflow service."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.roles import Role, SuggestionStatus, SuggestionType
from app.core.security import CurrentUser
from app.db.session import get_db
from app.models.approval import Suggestion
from app.models.audit import AuditEvent
from app.models.user import User
from app.schemas.approval import (
    ApproveRequest,
    EditRequest,
    ExecuteResponse,
    ExecutionRead,
    RejectRequest,
    SuggestionDetail,
    SuggestionList,
    SuggestionSummary,
)
from app.schemas.audit import AuditEventRead
from app.services import approvals as approval_service

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _detail(db: Session, suggestion: Suggestion) -> SuggestionDetail:
    events = list(
        db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.entity_type == "suggestion",
                AuditEvent.entity_id == suggestion.id,
            )
            .order_by(AuditEvent.created_at.asc())
        )
    )
    detail = SuggestionDetail.model_validate(suggestion)
    return detail.model_copy(
        update={"audit_events": [AuditEventRead.model_validate(event) for event in events]}
    )


def _require_view_rights(user: User, suggestion: Suggestion) -> None:
    if user.role == Role.TEACHER and suggestion.assigned_to_id != user.id:
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "forbidden",
            "You can only view suggestions assigned to you.",
        )


@router.get("", response_model=SuggestionList)
def list_approvals(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[SuggestionStatus | None, Query(alias="status")] = None,
    suggestion_type: Annotated[SuggestionType | None, Query(alias="type")] = None,
    assigned_to: Annotated[str | None, Query()] = None,
    created_after: Annotated[datetime | None, Query()] = None,
    created_before: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    sort: Annotated[Literal["created_at", "-created_at"], Query()] = "-created_at",
) -> SuggestionList:
    """List suggestions with the documented filters."""
    if user.role == Role.TEACHER:
        assigned_to = user.id

    items, total = approval_service.list_suggestions(
        db,
        status_filter=status_filter.value if status_filter else None,
        type_filter=suggestion_type.value if suggestion_type else None,
        assigned_to=assigned_to,
        created_after=created_after,
        created_before=created_before,
        page=page,
        page_size=page_size,
        newest_first=sort == "-created_at",
    )
    return SuggestionList(
        items=[SuggestionSummary.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{suggestion_id}", response_model=SuggestionDetail)
def get_approval(
    suggestion_id: str,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Return one suggestion with evidence, payloads, and audit history."""
    suggestion = approval_service.get_suggestion(db, suggestion_id)
    _require_view_rights(user, suggestion)
    return _detail(db, suggestion)


@router.post("/{suggestion_id}/approve", response_model=SuggestionDetail)
def approve(
    suggestion_id: str,
    payload: ApproveRequest,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Approve a pending suggestion."""
    suggestion = approval_service.get_suggestion(db, suggestion_id)
    approval_service.approve(db, suggestion, user, payload.note)
    db.commit()
    return _detail(db, suggestion)


@router.post("/{suggestion_id}/edit", response_model=SuggestionDetail)
def edit(
    suggestion_id: str,
    payload: EditRequest,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Edit and approve a pending suggestion, preserving the original payload."""
    suggestion = approval_service.get_suggestion(db, suggestion_id)
    approval_service.edit(db, suggestion, user, payload.payload, payload.note)
    db.commit()
    return _detail(db, suggestion)


@router.post("/{suggestion_id}/reject", response_model=SuggestionDetail)
def reject(
    suggestion_id: str,
    payload: RejectRequest,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Reject a pending suggestion."""
    suggestion = approval_service.get_suggestion(db, suggestion_id)
    approval_service.reject(db, suggestion, user, payload.reason)
    db.commit()
    return _detail(db, suggestion)


@router.post("/{suggestion_id}/execute", response_model=ExecuteResponse)
def execute(
    suggestion_id: str,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ExecuteResponse:
    """Execute an approved or edited suggestion through the mock channel."""
    suggestion = approval_service.get_suggestion(db, suggestion_id)
    execution, event = approval_service.execute(db, suggestion, user)
    db.commit()
    return ExecuteResponse(
        execution=ExecutionRead.model_validate(execution),
        audit_event_id=event.id,
        suggestion=_detail(db, suggestion),
    )
