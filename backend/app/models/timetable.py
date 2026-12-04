"""Weekly timetable slots."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.ids import new_id
from app.core.time import UtcDateTime, utcnow
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.school import Room, SchoolClass, Staff

WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


class TimetableSlot(Base):
    """One scheduled lesson in the weekly timetable."""

    __tablename__ = "timetable_slots"
    __table_args__ = (
        CheckConstraint(
            "day IN ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')",
            name="ck_timetable_day",
        ),
        CheckConstraint("start_time < end_time", name="ck_timetable_time_order"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("slot"))
    class_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("classes.id"), nullable=False, index=True
    )
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    staff_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("staff.id"), nullable=False, index=True
    )
    room_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("rooms.id"), nullable=False, index=True
    )
    day: Mapped[str] = mapped_column(String(9), nullable=False, index=True)
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)
    end_time: Mapped[str] = mapped_column(String(5), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    school_class: Mapped["SchoolClass"] = relationship()
    staff: Mapped["Staff"] = relationship(back_populates="slots")
    room: Mapped["Room"] = relationship()
