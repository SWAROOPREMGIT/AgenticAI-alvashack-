"""Attendance request and response models."""

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.time import UtcTimestamp


class StudentBrief(BaseModel):
    """Student identity embedded in attendance responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str
    name: str


class AttendanceRecordRead(BaseModel):
    """One attendance row."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    student: StudentBrief
    date: date
    status: str
    note: str
    recorded_at: UtcTimestamp


class AttendanceRecordList(BaseModel):
    """Paginated attendance query response."""

    items: list[AttendanceRecordRead]
    page: int
    page_size: int
    total: int


class ImportBatchRead(BaseModel):
    """Result of one attendance or timetable import."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    filename: str
    status: str
    accepted_rows: int
    updated_rows: int
    rejected_rows: int
    errors: list[dict[str, Any]]
    created_at: UtcTimestamp
