"""Read-only audit log endpoint."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.roles import AUDIT_READ_ROLES, Role
from app.core.security import require_roles
from app.db.session import get_db
from app.models.audit import AuditEvent
from app.models.user import User
from app.schemas.audit import AuditEventRead, AuditList
from app.services.pagination import paginate

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=AuditList)
def list_audit_events(
    user: Annotated[User, Depends(require_roles(*(role.value for role in AUDIT_READ_ROLES)))],
    db: Annotated[Session, Depends(get_db)],
    actor_id: Annotated[str | None, Query()] = None,
    entity_type: Annotated[str | None, Query()] = None,
    entity_id: Annotated[str | None, Query()] = None,
    action: Annotated[str | None, Query()] = None,
    created_after: Annotated[datetime | None, Query()] = None,
    created_before: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AuditList:
    """List audit events. Counselors see only events they caused."""
    statement = select(AuditEvent)
    if user.role == Role.COUNSELOR:
        statement = statement.where(AuditEvent.actor_id == user.id)
    elif actor_id:
        statement = statement.where(AuditEvent.actor_id == actor_id)
    if entity_type:
        statement = statement.where(AuditEvent.entity_type == entity_type)
    if entity_id:
        statement = statement.where(AuditEvent.entity_id == entity_id)
    if action:
        statement = statement.where(AuditEvent.action == action)
    if created_after:
        statement = statement.where(AuditEvent.created_at >= created_after)
    if created_before:
        statement = statement.where(AuditEvent.created_at <= created_before)

    statement = statement.order_by(AuditEvent.created_at.desc())
    items, total = paginate(db, statement, page, page_size)
    return AuditList(
        items=[AuditEventRead.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )
