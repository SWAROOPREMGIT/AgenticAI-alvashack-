"""ORM models. Importing this package registers every table on the metadata."""

from app.db.base import Base
from app.models.approval import MessageDraft, Suggestion
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditEvent
from app.models.execution import ExecutionRecord
from app.models.imports import ImportBatch
from app.models.school import Room, SchoolClass, Staff, Student
from app.models.timetable import WEEKDAYS, TimetableSlot
from app.models.user import User

__all__ = [
    "WEEKDAYS",
    "AttendanceRecord",
    "AuditEvent",
    "Base",
    "ExecutionRecord",
    "ImportBatch",
    "MessageDraft",
    "Room",
    "SchoolClass",
    "Staff",
    "Student",
    "Suggestion",
    "TimetableSlot",
    "User",
]
