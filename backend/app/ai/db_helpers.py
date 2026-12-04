"""Shared database-to-AI translation helpers for AI routers."""

from __future__ import annotations

from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.school import Room, SchoolClass, Staff, Student
from app.models.timetable import TimetableSlot


def normalize_translation_review_status(value: str | None) -> str:
    """Map AI translation status to MessageDraft CHECK-constraint values."""
    return "reviewed" if value == "reviewed" else "unreviewed"


def is_subject_qualified(staff_subjects: list[str], target_subject: str) -> bool:
    """Return True when a staff member's subjects match or relate to the target."""
    target = target_subject.strip().lower()
    if not target:
        return False
    for subject in staff_subjects:
        candidate = subject.strip().lower()
        if candidate and (candidate == target or target in candidate or candidate in target):
            return True
    return False


def load_student(db: Session, student_id: str) -> Student:
    """Load a student by primary ID or raise a 404 ApiError."""
    student = db.get(Student, student_id)
    if student is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Student not found.")
    return student


def build_substitution_candidates(
    db: Session,
    slot: TimetableSlot,
    absent_staff_id: str,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Build deterministic candidate dicts and staff_ref -> staff_id lookup."""
    staff_members = list(db.scalars(select(Staff).where(Staff.id != absent_staff_id)))
    busy_staff_ids = {
        s.staff_id
        for s in db.scalars(
            select(TimetableSlot).where(
                TimetableSlot.day == slot.day,
                TimetableSlot.start_time < slot.end_time,
                TimetableSlot.end_time > slot.start_time,
            )
        )
    }
    candidates: list[dict[str, Any]] = []
    ref_to_id: dict[str, str] = {}
    for st in staff_members:
        weekly = len(list(db.scalars(select(TimetableSlot).where(TimetableSlot.staff_id == st.id))))
        is_free = st.id not in busy_staff_ids
        staff_subjects = list(st.subjects or [])
        ref_to_id[st.external_id] = st.id
        candidates.append(
            {
                "staff_ref": st.external_id,
                "staff_name": st.name,
                "subjects": staff_subjects,
                "is_free": is_free,
                "is_absent": False,
                "on_leave": False,
                "subject_qualified": is_subject_qualified(staff_subjects, slot.subject),
                "approved_general_substitute": False,
                "current_weekly_periods": weekly,
                "creates_clash": not is_free,
            }
        )
    return candidates, ref_to_id


def slot_to_ai_dict(slot: TimetableSlot) -> dict[str, Any]:
    """Convert a TimetableSlot ORM row into an AI-layer dictionary."""
    return {
        "slot_ref": slot.id,
        "class_ref": slot.class_id,
        "subject": slot.subject,
        "day": slot.day,
        "start_time": slot.start_time,
        "end_time": slot.end_time,
        "room_ref": slot.room_id,
    }


def load_clash_inputs(db: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load timetable slots and rooms shaped for ``detect_resource_clashes``."""
    rooms = list(db.scalars(select(Room)))
    classes = {c.id: c for c in db.scalars(select(SchoolClass))}
    staff_map = {s.id: s for s in db.scalars(select(Staff))}
    room_map = {r.id: r for r in rooms}

    slot_dicts: list[dict[str, Any]] = []
    for slot in db.scalars(select(TimetableSlot)):
        room = room_map.get(slot.room_id)
        staff = staff_map.get(slot.staff_id)
        school_class = classes.get(slot.class_id)
        slot_dicts.append(
            {
                "id": slot.id,
                "day": slot.day,
                "start_time": slot.start_time,
                "end_time": slot.end_time,
                "subject": slot.subject,
                "room_id": slot.room_id,
                "room_ref": room.external_id if room else slot.room_id,
                "room_name": room.name if room else slot.room_id,
                "staff_id": slot.staff_id,
                "staff_ref": staff.external_id if staff else slot.staff_id,
                "staff_name": staff.name if staff else slot.staff_id,
                "class_id": slot.class_id,
                "class_ref": school_class.external_id if school_class else slot.class_id,
                "class_name": school_class.name if school_class else slot.class_id,
            }
        )

    room_dicts = [
        {
            "id": r.id,
            "external_id": r.external_id,
            "name": r.name,
            "capacity": r.capacity,
            "resources": list(r.resources or []),
        }
        for r in rooms
    ]
    return slot_dicts, room_dicts
