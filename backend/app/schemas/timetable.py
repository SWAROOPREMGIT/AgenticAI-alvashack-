"""Timetable, room, and resource response models."""

from pydantic import BaseModel, ConfigDict

from app.core.time import UtcTimestamp
from app.schemas.attendance import ImportBatchRead


class ClassBrief(BaseModel):
    """Class identity embedded in timetable responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str
    name: str
    grade: int


class StaffBrief(BaseModel):
    """Staff identity embedded in timetable responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str
    name: str


class RoomRead(BaseModel):
    """A room and its resources."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str
    name: str
    capacity: int
    resources: list[str]
    created_at: UtcTimestamp


class RoomList(BaseModel):
    """All rooms known to the school."""

    items: list[RoomRead]


class TimetableSlotRead(BaseModel):
    """One scheduled lesson."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    school_class: ClassBrief
    subject: str
    staff: StaffBrief
    room: RoomRead
    day: str
    start_time: str
    end_time: str


class TimetableSlotList(BaseModel):
    """Timetable slots matching the query."""

    items: list[TimetableSlotRead]
    page: int
    page_size: int
    total: int


__all__ = [
    "ClassBrief",
    "ImportBatchRead",
    "RoomList",
    "RoomRead",
    "StaffBrief",
    "TimetableSlotList",
    "TimetableSlotRead",
]
