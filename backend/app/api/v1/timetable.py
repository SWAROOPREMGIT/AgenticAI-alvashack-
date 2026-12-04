"""Timetable query and import endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.roles import Role
from app.core.security import CurrentUser, require_roles
from app.db.session import get_db
from app.models.school import Staff
from app.models.timetable import TimetableSlot
from app.models.user import User
from app.schemas.attendance import ImportBatchRead
from app.schemas.timetable import TimetableSlotList, TimetableSlotRead
from app.services import imports as import_service
from app.services.pagination import paginate

router = APIRouter(prefix="/timetable", tags=["timetable"])


@router.get("/slots", response_model=TimetableSlotList)
def list_slots(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    class_id: Annotated[str | None, Query()] = None,
    staff_id: Annotated[str | None, Query()] = None,
    room_id: Annotated[str | None, Query()] = None,
    day: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> TimetableSlotList:
    """List timetable slots. Teachers see only their own lessons."""
    statement = select(TimetableSlot)
    if user.role == Role.TEACHER:
        staff = db.scalar(select(Staff).where(Staff.user_id == user.id))
        if staff is None:
            return TimetableSlotList(items=[], page=page, page_size=page_size, total=0)
        statement = statement.where(TimetableSlot.staff_id == staff.id)
    elif staff_id:
        statement = statement.where(TimetableSlot.staff_id == staff_id)
    if class_id:
        statement = statement.where(TimetableSlot.class_id == class_id)
    if room_id:
        statement = statement.where(TimetableSlot.room_id == room_id)
    if day:
        statement = statement.where(TimetableSlot.day == day)

    statement = statement.order_by(TimetableSlot.day.asc(), TimetableSlot.start_time.asc())
    items, total = paginate(db, statement, page, page_size)
    return TimetableSlotList(
        items=[TimetableSlotRead.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post("/import", response_model=ImportBatchRead, status_code=status.HTTP_201_CREATED)
def import_timetable(
    user: Annotated[User, Depends(require_roles(Role.ADMIN.value))],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File(description="Timetable CSV file")],
) -> ImportBatchRead:
    """Upload a timetable CSV. Invalid files are rejected without partial writes."""
    content = file.file.read()
    batch = import_service.import_timetable(db, actor=user, filename=file.filename, content=content)
    return ImportBatchRead.model_validate(batch)
