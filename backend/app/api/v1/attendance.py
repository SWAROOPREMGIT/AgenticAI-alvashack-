"""Attendance query and import endpoints."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.roles import Role
from app.core.security import require_roles
from app.db.session import get_db
from app.models.attendance import AttendanceRecord
from app.models.school import Student
from app.models.user import User
from app.schemas.attendance import AttendanceRecordList, AttendanceRecordRead, ImportBatchRead
from app.services import imports as import_service
from app.services.pagination import paginate

router = APIRouter(prefix="/attendance", tags=["attendance"])

READ_ROLES = (Role.ADMIN.value, Role.COORDINATOR.value, Role.COUNSELOR.value)


@router.get("/records", response_model=AttendanceRecordList)
def list_records(
    user: Annotated[User, Depends(require_roles(*READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    student_id: Annotated[str | None, Query()] = None,
    class_id: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AttendanceRecordList:
    """List attendance rows with student, class, status, and date filters."""
    statement = select(AttendanceRecord)
    if student_id:
        statement = statement.where(AttendanceRecord.student_id == student_id)
    if status_filter:
        statement = statement.where(AttendanceRecord.status == status_filter)
    if date_from:
        statement = statement.where(AttendanceRecord.date >= date_from)
    if date_to:
        statement = statement.where(AttendanceRecord.date <= date_to)
    if class_id:
        statement = statement.join(Student).where(Student.school_class_id == class_id)

    statement = statement.order_by(AttendanceRecord.date.desc(), AttendanceRecord.student_id.asc())
    items, total = paginate(db, statement, page, page_size)
    return AttendanceRecordList(
        items=[AttendanceRecordRead.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post("/import", response_model=ImportBatchRead, status_code=status.HTTP_201_CREATED)
def import_attendance(
    user: Annotated[User, Depends(require_roles(Role.ADMIN.value))],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File(description="Attendance CSV file")],
) -> ImportBatchRead:
    """Upload an attendance CSV. Invalid files are rejected without partial writes."""
    content = file.file.read()
    batch = import_service.import_attendance(
        db, actor=user, filename=file.filename, content=content
    )
    return ImportBatchRead.model_validate(batch)
