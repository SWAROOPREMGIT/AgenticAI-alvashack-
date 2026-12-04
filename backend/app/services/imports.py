"""CSV import with row-level validation.

Imports are atomic: if any row fails validation, no attendance or timetable rows
are written. The failed attempt is still recorded in the import history so the
rejection reasons can be reviewed.
"""

import csv
import io
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.time import utcnow
from app.models.attendance import ATTENDANCE_STATUSES, AttendanceRecord
from app.models.imports import ImportBatch
from app.models.school import Room, SchoolClass, Staff, Student
from app.models.timetable import WEEKDAYS, TimetableSlot
from app.models.user import User
from app.services import audit

ATTENDANCE_COLUMNS = ("student_external_id", "date", "status", "note")
TIMETABLE_COLUMNS = (
    "class_external_id",
    "subject",
    "staff_external_id",
    "room_external_id",
    "day",
    "start_time",
    "end_time",
)

MAX_ATTENDANCE_AGE_DAYS = 366
MAX_NOTE_LENGTH = 255

RowError = dict[str, Any]


def _safe_filename(filename: str | None) -> str:
    name = Path(filename or "upload.csv").name
    return name[:255] or "upload.csv"


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ApiError(
            status.HTTP_400_BAD_REQUEST,
            "bad_request",
            "The uploaded file must be UTF-8 encoded text.",
        ) from exc


def _read_rows(text: str, expected: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text))
    headers = tuple((header or "").strip() for header in (reader.fieldnames or []))
    if headers != expected:
        raise ApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            "The CSV header does not match the documented format.",
            {
                "expected": list(expected),
                "received": list(headers),
            },
        )

    rows: list[tuple[int, dict[str, str]]] = []
    for line_number, raw in enumerate(reader, start=2):
        if raw is None:
            continue
        values = {key: (value or "").strip() for key, value in raw.items() if key is not None}
        if not any(values.values()):
            continue
        rows.append((line_number, values))
    return rows


def _record_rejection(
    db: Session,
    *,
    actor: User,
    kind: str,
    filename: str,
    errors: list[RowError],
) -> ImportBatch:
    batch = ImportBatch(
        kind=kind,
        filename=_safe_filename(filename),
        status="rejected",
        accepted_rows=0,
        updated_rows=0,
        rejected_rows=len(errors),
        errors=errors,
        created_by_id=actor.id,
    )
    db.add(batch)
    db.flush()
    audit.record(
        db,
        actor=actor,
        entity_type="import",
        entity_id=batch.id,
        action="import_rejected",
        after={"kind": kind, "filename": batch.filename, "errors": len(errors)},
    )
    db.commit()
    return batch


def _fail(db: Session, *, batch: ImportBatch, errors: list[RowError]) -> None:
    raise ApiError(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "validation_error",
        "The import was rejected; no rows were saved.",
        {"import_id": batch.id, "errors": errors},
    )


def import_attendance(
    db: Session, *, actor: User, filename: str | None, content: bytes
) -> ImportBatch:
    """Validate and apply an attendance CSV as a single unit of work."""
    rows = _read_rows(_decode(content), ATTENDANCE_COLUMNS)
    if not rows:
        batch = _record_rejection(
            db,
            actor=actor,
            kind="attendance",
            filename=_safe_filename(filename),
            errors=[{"row": 0, "field": "file", "message": "The file has no data rows."}],
        )
        _fail(
            db,
            batch=batch,
            errors=[{"row": 0, "field": "file", "message": "The file has no data rows."}],
        )

    students = {student.external_id: student for student in db.scalars(select(Student))}
    existing = {
        (record.student_id, record.date): record for record in db.scalars(select(AttendanceRecord))
    }

    today = utcnow().date()
    oldest = today - timedelta(days=MAX_ATTENDANCE_AGE_DAYS)
    errors: list[RowError] = []
    seen: set[tuple[str, date]] = set()
    prepared: list[tuple[Student, date, str, str]] = []

    for line_number, row in rows:
        student_external_id = row.get("student_external_id", "")
        raw_date = row.get("date", "")
        attendance_status = row.get("status", "")
        note = row.get("note", "")

        student = students.get(student_external_id)
        if not student_external_id:
            errors.append(
                {"row": line_number, "field": "student_external_id", "message": "Required."}
            )
        elif student is None:
            errors.append(
                {
                    "row": line_number,
                    "field": "student_external_id",
                    "message": f"Unknown student '{student_external_id}'.",
                }
            )

        parsed_date: date | None = None
        try:
            parsed_date = date.fromisoformat(raw_date)
        except ValueError:
            errors.append(
                {
                    "row": line_number,
                    "field": "date",
                    "message": "Use an ISO date such as 2026-11-02.",
                }
            )
        else:
            if parsed_date > today:
                errors.append(
                    {
                        "row": line_number,
                        "field": "date",
                        "message": "Attendance cannot be recorded for a future date.",
                    }
                )
            elif parsed_date < oldest:
                errors.append(
                    {
                        "row": line_number,
                        "field": "date",
                        "message": (
                            f"Dates older than {MAX_ATTENDANCE_AGE_DAYS} days are "
                            "outside the import window."
                        ),
                    }
                )

        if attendance_status not in ATTENDANCE_STATUSES:
            errors.append(
                {
                    "row": line_number,
                    "field": "status",
                    "message": f"Allowed values: {', '.join(ATTENDANCE_STATUSES)}.",
                }
            )

        if len(note) > MAX_NOTE_LENGTH:
            errors.append(
                {
                    "row": line_number,
                    "field": "note",
                    "message": f"Notes are limited to {MAX_NOTE_LENGTH} characters.",
                }
            )

        if student is not None and parsed_date is not None:
            key = (student.id, parsed_date)
            if key in seen:
                errors.append(
                    {
                        "row": line_number,
                        "field": "date",
                        "message": "This student already has a row for this date in the file.",
                    }
                )
            else:
                seen.add(key)

        if (
            student is not None
            and parsed_date is not None
            and attendance_status in ATTENDANCE_STATUSES
        ):
            prepared.append((student, parsed_date, attendance_status, note))

    if errors:
        batch = _record_rejection(
            db,
            actor=actor,
            kind="attendance",
            filename=_safe_filename(filename),
            errors=errors,
        )
        _fail(db, batch=batch, errors=errors)

    created = 0
    updated = 0
    for student, record_date, attendance_status, note in prepared:
        record = existing.get((student.id, record_date))
        if record is None:
            db.add(
                AttendanceRecord(
                    student_id=student.id,
                    date=record_date,
                    status=attendance_status,
                    note=note,
                )
            )
            created += 1
        else:
            record.status = attendance_status
            record.note = note
            updated += 1

    batch = ImportBatch(
        kind="attendance",
        filename=_safe_filename(filename),
        status="completed",
        accepted_rows=created,
        updated_rows=updated,
        rejected_rows=0,
        errors=[],
        created_by_id=actor.id,
    )
    db.add(batch)
    db.flush()
    audit.record(
        db,
        actor=actor,
        entity_type="import",
        entity_id=batch.id,
        action="imported",
        after={
            "kind": "attendance",
            "filename": batch.filename,
            "accepted_rows": created,
            "updated_rows": updated,
        },
    )
    db.commit()
    return batch


def _parse_time(value: str) -> str | None:
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M")
    except ValueError:
        return None


def _overlaps(first_start: str, first_end: str, second_start: str, second_end: str) -> bool:
    return first_start < second_end and second_start < first_end


def import_timetable(
    db: Session, *, actor: User, filename: str | None, content: bytes
) -> ImportBatch:
    """Validate and apply a timetable CSV as a single unit of work."""
    rows = _read_rows(_decode(content), TIMETABLE_COLUMNS)
    if not rows:
        errors = [{"row": 0, "field": "file", "message": "The file has no data rows."}]
        batch = _record_rejection(
            db, actor=actor, kind="timetable", filename=_safe_filename(filename), errors=errors
        )
        _fail(db, batch=batch, errors=errors)

    classes = {item.external_id: item for item in db.scalars(select(SchoolClass))}
    staff = {item.external_id: item for item in db.scalars(select(Staff))}
    rooms = {item.external_id: item for item in db.scalars(select(Room))}
    existing = list(db.scalars(select(TimetableSlot)))

    errors: list[RowError] = []
    prepared: list[tuple[SchoolClass, str, Staff, Room, str, str, str]] = []
    occupied: list[tuple[str, str, str, str, str, str]] = [
        (slot.day, slot.class_id, slot.staff_id, slot.room_id, slot.start_time, slot.end_time)
        for slot in existing
    ]

    for line_number, row in rows:
        class_external_id = row.get("class_external_id", "")
        subject = row.get("subject", "")
        staff_external_id = row.get("staff_external_id", "")
        room_external_id = row.get("room_external_id", "")
        day = row.get("day", "")
        start_time = _parse_time(row.get("start_time", ""))
        end_time = _parse_time(row.get("end_time", ""))

        line_errors: list[RowError] = []
        if not subject:
            line_errors.append({"row": line_number, "field": "subject", "message": "Required."})
        if len(subject) > 80:
            line_errors.append(
                {"row": line_number, "field": "subject", "message": "Limit is 80 characters."}
            )

        school_class = classes.get(class_external_id)
        if school_class is None:
            line_errors.append(
                {
                    "row": line_number,
                    "field": "class_external_id",
                    "message": f"Unknown class '{class_external_id}'.",
                }
            )

        teacher = staff.get(staff_external_id)
        if teacher is None:
            line_errors.append(
                {
                    "row": line_number,
                    "field": "staff_external_id",
                    "message": f"Unknown staff member '{staff_external_id}'.",
                }
            )

        room = rooms.get(room_external_id)
        if room is None:
            line_errors.append(
                {
                    "row": line_number,
                    "field": "room_external_id",
                    "message": f"Unknown room '{room_external_id}'.",
                }
            )

        if day not in WEEKDAYS:
            line_errors.append(
                {
                    "row": line_number,
                    "field": "day",
                    "message": f"Use a full weekday name: {', '.join(WEEKDAYS)}.",
                }
            )
        if start_time is None or end_time is None:
            line_errors.append(
                {
                    "row": line_number,
                    "field": "start_time",
                    "message": "Times must use 24-hour HH:MM format.",
                }
            )
        elif start_time >= end_time:
            line_errors.append(
                {
                    "row": line_number,
                    "field": "start_time",
                    "message": "The start time must be before the end time.",
                }
            )

        if (
            school_class is not None
            and teacher is not None
            and room is not None
            and day in WEEKDAYS
            and start_time is not None
            and end_time is not None
            and start_time < end_time
        ):
            for (
                other_day,
                other_class,
                other_staff,
                other_room,
                other_start,
                other_end,
            ) in occupied:
                if other_day != day:
                    continue
                if not _overlaps(start_time, end_time, other_start, other_end):
                    continue
                if other_room == room.id:
                    line_errors.append(
                        {
                            "row": line_number,
                            "field": "room_external_id",
                            "message": (
                                f"Room '{room_external_id}' is already booked "
                                "for an overlapping time."
                            ),
                        }
                    )
                if other_class == school_class.id:
                    line_errors.append(
                        {
                            "row": line_number,
                            "field": "class_external_id",
                            "message": "The class already has a lesson at this time.",
                        }
                    )
                if other_staff == teacher.id:
                    line_errors.append(
                        {
                            "row": line_number,
                            "field": "staff_external_id",
                            "message": "The staff member already teaches at this time.",
                        }
                    )

        errors.extend(line_errors)
        if not line_errors and school_class and teacher and room and start_time and end_time:
            prepared.append((school_class, subject, teacher, room, day, start_time, end_time))
            occupied.append((day, school_class.id, teacher.id, room.id, start_time, end_time))

    if errors:
        batch = _record_rejection(
            db,
            actor=actor,
            kind="timetable",
            filename=_safe_filename(filename),
            errors=errors,
        )
        _fail(db, batch=batch, errors=errors)

    for school_class, subject, teacher, room, day, start_time, end_time in prepared:
        db.add(
            TimetableSlot(
                class_id=school_class.id,
                subject=subject,
                staff_id=teacher.id,
                room_id=room.id,
                day=day,
                start_time=start_time,
                end_time=end_time,
            )
        )

    batch = ImportBatch(
        kind="timetable",
        filename=_safe_filename(filename),
        status="completed",
        accepted_rows=len(prepared),
        updated_rows=0,
        rejected_rows=0,
        errors=[],
        created_by_id=actor.id,
    )
    db.add(batch)
    db.flush()
    audit.record(
        db,
        actor=actor,
        entity_type="import",
        entity_id=batch.id,
        action="imported",
        after={
            "kind": "timetable",
            "filename": batch.filename,
            "accepted_rows": len(prepared),
        },
    )
    db.commit()
    return batch
