"""School structure: classes, rooms, staff, and students."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.ids import new_id
from app.core.time import UtcDateTime, utcnow
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.attendance import AttendanceRecord
    from app.models.timetable import TimetableSlot


class SchoolClass(Base):
    """A class group, for example Grade 8A."""

    __tablename__ = "classes"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("cls"))
    external_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    grade: Mapped[int] = mapped_column(Integer, nullable=False)
    homeroom_staff_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("staff.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    students: Mapped[list["Student"]] = relationship(back_populates="school_class")


class Room(Base):
    """A physical room or resource that can be double-booked."""

    __tablename__ = "rooms"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("rm"))
    external_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resources: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)


class Staff(Base):
    """A teacher, coordinator, or counselor."""

    __tablename__ = "staff"
    __table_args__ = (CheckConstraint("max_weekly_load > 0", name="ck_staff_max_weekly_load"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("stf"))
    external_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subjects: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    max_weekly_load: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    user_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("users.id"), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    slots: Mapped[list["TimetableSlot"]] = relationship(back_populates="staff")


class Student(Base):
    """A synthetic student record. Never store real student data here."""

    __tablename__ = "students"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("stu"))
    external_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    school_class_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("classes.id"), nullable=False, index=True
    )
    guardian_name: Mapped[str] = mapped_column(String(120), nullable=False)
    guardian_phone: Mapped[str] = mapped_column(String(40), nullable=False)
    guardian_email: Mapped[str] = mapped_column(String(255), nullable=False)
    support_flags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    school_class: Mapped[SchoolClass] = relationship(back_populates="students")
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(back_populates="student")

    @property
    def class_name(self) -> str:
        """Return the class name for display."""
        return self.school_class.name if self.school_class else ""
