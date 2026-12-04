"""Deterministic synthetic demo dataset and CSV export.

Run ``python -m app.seed`` from ``backend/`` to drop, recreate, and repopulate
the development database, then refresh the CSV fixtures in ``data/``.

The dataset is anchored to a fixed demo date so the committed CSV files are
reproducible. Only the school calendar relative to that date is generated.
"""

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.time import utcnow
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (
    AttendanceRecord,
    MessageDraft,
    Room,
    SchoolClass,
    Staff,
    Student,
    Suggestion,
    TimetableSlot,
    User,
)
from app.services import audit, two_factor

DEMO_REFERENCE_DATE = date(2026, 12, 4)
DEMO_PASSWORD = "demo-password"
#: Fixed TOTP secret for the seeded teacher account so the demo and the test
#: suite can generate valid codes. Synthetic demo data only. 160-bit base32.
DEMO_TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
HISTORY_SCHOOL_DAYS = 30
WARNING_WINDOW_DAYS = 15
ATTENDANCE_THRESHOLD = 0.25

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"

PERIODS = (
    ("09:00", "09:45"),
    ("09:50", "10:35"),
    ("10:50", "11:35"),
    ("11:40", "12:25"),
    ("13:15", "14:00"),
    ("14:05", "14:50"),
)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")

USER_SEEDS = (
    ("usr_admin", "Demo Administrator", "admin@example.edu", "admin"),
    ("usr_coordinator", "Demo Coordinator", "coordinator@example.edu", "coordinator"),
    ("usr_counselor", "Demo Counselor", "counselor@example.edu", "counselor"),
    ("usr_teacher", "Demo Teacher", "teacher@example.edu", "teacher"),
)

STAFF_SEEDS = (
    ("STF-001", "Teacher 001", ["Mathematics"]),
    ("STF-002", "Teacher 002", ["Science"]),
    ("STF-003", "Teacher 003", ["English"]),
    ("STF-004", "Teacher 004", ["Kannada"]),
    ("STF-005", "Teacher 005", ["Hindi"]),
    ("STF-006", "Teacher 006", ["Social Science"]),
    ("STF-007", "Teacher 007", ["Computer Science"]),
    ("STF-008", "Teacher 008", ["Physical Education"]),
)

CLASS_SEEDS = (
    ("CLS-08A", "Grade 8A", 8, "RM-08A"),
    ("CLS-08B", "Grade 8B", 8, "RM-08B"),
    ("CLS-09A", "Grade 9A", 9, "RM-09A"),
)

ROOM_SEEDS = (
    ("RM-08A", "Room 8A", 36, ["projector"]),
    ("RM-08B", "Room 8B", 36, ["projector"]),
    ("RM-09A", "Room 9A", 38, ["projector"]),
    ("RM-LAB", "Science Lab", 30, ["lab benches"]),
    ("RM-LIB", "Library", 40, ["library"]),
    ("RM-COMP", "Computer Lab", 30, ["computers"]),
)

STUDENTS_PER_CLASS = 10

DRAFT_CONTENT = {
    "en": {
        "subject": "Supporting regular attendance",
        "body": (
            "Dear guardian, we would like to share that your child has missed several "
            "school days in the last three weeks. We want to understand how we can "
            "support regular attendance. Could you please contact the school counselor "
            "this week to discuss a plan? We are happy to arrange a meeting at a time "
            "that suits your family. Thank you for your partnership. School Office"
        ),
    },
    "kn": {
        "subject": "ನಿಯಮಿತ ಹಾಜರಾತಿಗೆ ಸಹಾಯ",
        "body": (
            "ಆತ್ಮೀಯ ಪಾಲಕರೇ, ಕಳೆದ ಮೂರು ವಾರಗಳಲ್ಲಿ ನಿಮ್ಮ ಮಗು ಹಲವಾರು ಶಾಲಾ ದಿನಗಳನ್ನು "
            "ತಪ್ಪಿಸಿಕೊಂಡಿದೆ ಎಂದು ತಿಳಿಸಲು ಬಯಸುತ್ತೇವೆ. ನಿಯಮಿತ ಹಾಜರಾತಿಗೆ ನಾವು ಹೇಗೆ "
            "ಸಹಾಯ ಮಾಡಬಹುದು ಎಂಬುದನ್ನು ಅರ್ಥಮಾಡಿಕೊಳ್ಳಲು ಇಚ್ಛಿಸುತ್ತೇವೆ. ದಯವಿಟ್ಟು ಈ "
            "ವಾರ ಶಾಲೆಯ ಸಲಹೆಗಾರರನ್ನು ಸಂಪರ್ಕಿಸಿ ಯೋಜನೆಯನ್ನು ಚರ್ಚಿಸಬಹುದೇ? ನಿಮ್ಮ "
            "ಕುಟುಂಬಕ್ಕೆ ಸೂಕ್ತವಾದ ಸಮಯದಲ್ಲಿ ಸಭೆ ಏರ್ಪಡಿಸಲು ನಾವು ಸಿದ್ಧರಿದ್ದೇವೆ. "
            "ಧನ್ಯವಾದಗಳು. ಶಾಲಾ ಕಚೇರಿ."
        ),
    },
    "hi": {
        "subject": "नियमित उपस्थिति में सहायता",
        "body": (
            "प्रिय अभिभावक, हम आपको यह बताना चाहते हैं कि पिछले तीन सप्ताह में आपके "
            "बच्चे ने कई स्कूल दिवस छोड़े हैं। हम समझना चाहते हैं कि नियमित उपस्थिति में "
            "हम किस प्रकार सहायता कर सकते हैं। कृपया इस सप्ताह स्कूल काउंसलर से संपर्क "
            "कर योजना पर चर्चा करें। आपके परिवार के अनुकूल समय पर बैठक की व्यवस्था "
            "करने में हमें खुशी होगी। धन्यवाद। स्कूल कार्यालय।"
        ),
    },
}


def school_days(end: date, count: int) -> list[date]:
    """Return ``count`` Monday-to-Friday school days ending on ``end``."""
    days: list[date] = []
    cursor = end
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    return list(reversed(days))


def _attendance_status(student_index: int, day_index: int) -> str:
    """Return a deterministic attendance status for a synthetic student."""
    thresholds = {0: 38, 1: 22, 2: 16, 3: 10}
    threshold = thresholds.get(student_index, 4)
    pattern = (student_index * 17 + day_index * 31) % 100
    if pattern < threshold:
        return "absent"
    if pattern < threshold + 4:
        return "late"
    if pattern < threshold + 6:
        return "excused"
    return "present"


def _seed_users(db: Session) -> dict[str, User]:
    users: dict[str, User] = {}
    password_hash = hash_password(DEMO_PASSWORD)
    for user_id, name, email, role in USER_SEEDS:
        user = User(
            id=user_id,
            name=name,
            email=email,
            password_hash=password_hash,
            role=role,
            is_active=True,
        )
        if role == "teacher":
            # The demo teacher is pre-enrolled so 2FA can be demonstrated and
            # tested without a manual setup step. Other roles opt in later.
            user.two_factor_required = True
            user.totp_enabled = True
            user.totp_secret_encrypted = two_factor.encrypt_secret(DEMO_TOTP_SECRET)
            user.totp_confirmed_at = utcnow()
            user.recovery_code_hashes = []
        db.add(user)
        users[role] = user
    db.flush()
    return users


def _seed_school(db: Session) -> tuple[dict[str, Staff], dict[str, SchoolClass], dict[str, Room]]:
    staff: dict[str, Staff] = {}
    for index, (external_id, name, subjects) in enumerate(STAFF_SEEDS):
        member = Staff(
            external_id=external_id,
            name=name,
            email=f"staff{index + 1:03d}@example.edu",
            subjects=subjects,
            max_weekly_load=30,
        )
        db.add(member)
        staff[external_id] = member

    rooms: dict[str, Room] = {}
    for external_id, name, capacity, resources in ROOM_SEEDS:
        room = Room(
            external_id=external_id,
            name=name,
            capacity=capacity,
            resources=resources,
        )
        db.add(room)
        rooms[external_id] = room

    db.flush()

    classes: dict[str, SchoolClass] = {}
    for external_id, name, grade, _room in CLASS_SEEDS:
        school_class = SchoolClass(
            external_id=external_id,
            name=name,
            grade=grade,
            homeroom_staff_id=None,
        )
        db.add(school_class)
        classes[external_id] = school_class
    db.flush()

    for class_index, (class_external_id, _name, _grade, _room) in enumerate(CLASS_SEEDS):
        school_class = classes[class_external_id]
        school_class.homeroom_staff_id = list(staff.values())[class_index].id

        for student_index in range(STUDENTS_PER_CLASS):
            identity = class_external_id.replace("CLS-", "")
            serial = f"{identity}-{student_index + 1:02d}"
            student = Student(
                external_id=f"STU-{identity}{student_index + 1:02d}",
                name=f"Student {serial}",
                school_class_id=school_class.id,
                guardian_name=f"Guardian {serial}",
                guardian_phone=f"+91-90000-{class_index * 10 + student_index + 1:05d}",
                guardian_email=f"guardian.{identity.lower()}{student_index + 1:02d}@example.edu",
                support_flags=["synthetic"],
            )
            db.add(student)

    db.flush()
    return staff, classes, rooms


def _seed_timetable(
    db: Session,
    staff: dict[str, Staff],
    classes: dict[str, SchoolClass],
    rooms: dict[str, Room],
) -> None:
    teacher_list = list(staff.values())
    class_list = list(classes.values())

    for class_index, school_class in enumerate(class_list):
        home_room = rooms[CLASS_SEEDS[class_index][3]]
        for day_index, day in enumerate(WEEKDAYS):
            for period_index, (start_time, end_time) in enumerate(PERIODS):
                teacher = teacher_list[
                    (class_index * 2 + day_index + period_index) % len(teacher_list)
                ]
                room = home_room
                # One deliberate room double-booking for the clash demo.
                if class_index == 1 and day_index == 0 and period_index == 0:
                    room = rooms["RM-08A"]
                db.add(
                    TimetableSlot(
                        class_id=school_class.id,
                        subject=teacher.subjects[0],
                        staff_id=teacher.id,
                        room_id=room.id,
                        day=day,
                        start_time=start_time,
                        end_time=end_time,
                    )
                )
    db.flush()


def _seed_attendance(db: Session, days: list[date]) -> dict[str, int]:
    """Create attendance rows and return the student id to absences mapping."""
    students = list(db.scalars(select(Student).order_by(Student.external_id)))
    absent_counts: dict[str, int] = {}

    for student_index, student in enumerate(students):
        absences = 0
        for day_index, school_day in enumerate(days):
            status = _attendance_status(student_index, day_index)
            if status == "absent":
                absences += 1
            db.add(
                AttendanceRecord(
                    student_id=student.id,
                    date=school_day,
                    status=status,
                    note="Synthetic attendance record.",
                )
            )
        absent_counts[student.id] = absences
    db.flush()
    return absent_counts


def _window_evidence(db: Session, student: Student, days: list[date]) -> dict[str, Any]:
    records = list(
        db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.student_id == student.id,
                AttendanceRecord.date >= days[0],
            )
        )
    )
    records.sort(key=lambda item: item.date)
    absence_days = sum(1 for item in records if item.status == "absent")
    excused_days = sum(1 for item in records if item.status == "excused")
    late_days = sum(1 for item in records if item.status == "late")
    scheduled_days = len(records)

    current_consecutive = 0
    for item in reversed(records):
        if item.status == "absent":
            current_consecutive += 1
        else:
            break

    recent = records[-5:]
    prior = records[:-5]
    recent_rate = (
        sum(1 for item in recent if item.status == "absent") / len(recent) if recent else 0.0
    )
    prior_rate = sum(1 for item in prior if item.status == "absent") / len(prior) if prior else 0.0

    absence_rate = absence_days / scheduled_days if scheduled_days else 0.0
    signals: list[str] = []
    if absence_rate >= ATTENDANCE_THRESHOLD:
        signals.append("elevated_absence_rate")
    if current_consecutive >= 2:
        signals.append("consecutive_absences")
    if recent_rate > prior_rate:
        signals.append("declining_trend")
    if late_days >= 3:
        signals.append("frequent_lateness")

    return {
        "window_days": WARNING_WINDOW_DAYS,
        "scheduled_days": scheduled_days,
        "absent_days": absence_days,
        "excused_days": excused_days,
        "unexcused_days": max(absence_days - excused_days, 0),
        "late_days": late_days,
        "absence_rate": round(absence_rate, 3),
        "threshold": ATTENDANCE_THRESHOLD,
        "current_consecutive": current_consecutive,
        "recent_rate": round(recent_rate, 3),
        "prior_rate": round(prior_rate, 3),
        "signals": signals,
    }


def _seed_suggestions(
    db: Session,
    users: dict[str, User],
    days: list[date],
    absent_counts: dict[str, int],
) -> None:
    students = list(db.scalars(select(Student).order_by(Student.external_id)))
    ranked = sorted(students, key=lambda item: absent_counts.get(item.id, 0), reverse=True)

    for rank, student in enumerate(ranked[:2]):
        evidence = _window_evidence(db, student, days[-WARNING_WINDOW_DAYS:])
        title = f"Attendance risk: {student.school_class.name} - {student.name}"
        explanation = (
            f"Absent on {evidence['absent_days']} of {evidence['scheduled_days']} "
            f"school days in the {evidence['window_days']}-day window "
            f"({evidence['absence_rate']:.0%}), against a review threshold of "
            f"{evidence['threshold']:.0%}. Current consecutive absences: "
            f"{evidence['current_consecutive']}. This is a signal for staff review, "
            "not a conclusion about the cause."
        )
        suggestion = Suggestion(
            type="attendance_warning",
            status="pending",
            title=title,
            summary=(
                f"{evidence['absent_days']} absences in the last "
                f"{evidence['window_days']} school days."
            ),
            explanation=explanation,
            evidence=evidence,
            original_payload={
                "student_id": student.id,
                "student_external_id": student.external_id,
                "class_id": student.school_class_id,
                "window_days": evidence["window_days"],
                "recommended_action": (
                    "Counselor contact within one school day; optional parent message draft."
                    if rank == 0
                    else "Teacher check-in within two school days; monitor for one week."
                ),
                "owner_role": "counselor" if rank == 0 else "teacher",
                "evidence": evidence,
            },
            assigned_to_id=users["counselor"].id,
            created_by_id=users["admin"].id,
        )
        db.add(suggestion)
        db.flush()

        if rank == 0:
            message = Suggestion(
                type="parent_message",
                status="pending",
                title=f"Parent message draft: {student.name}",
                summary="Attendance follow-up message in English, Kannada, and Hindi.",
                explanation=(
                    "Drafted because the attendance warning for this student is "
                    "pending counselor review. No message is sent without approval."
                ),
                evidence={
                    "student_id": student.id,
                    "linked_suggestion_id": suggestion.id,
                    "languages": ["en", "kn", "hi"],
                    "attendance_evidence": evidence,
                },
                original_payload={
                    "student_id": student.id,
                    "intent": "attendance_follow_up",
                    "language": "en",
                },
                assigned_to_id=users["counselor"].id,
                created_by_id=users["admin"].id,
            )
            db.add(message)
            db.flush()
            for language in ("en", "kn", "hi"):
                content = DRAFT_CONTENT[language]
                db.add(
                    MessageDraft(
                        suggestion_id=message.id,
                        language=language,
                        subject=content["subject"],
                        body=content["body"],
                        redaction_applied=True,
                        send_status="draft",
                        translation_review_status="unreviewed",
                    )
                )

    db.flush()


def seed_database(db: Session, *, reset: bool = True) -> dict[str, int]:
    """Create the synthetic demo dataset and return row counts."""
    if reset:
        Base.metadata.drop_all(bind=db.get_bind())
        Base.metadata.create_all(bind=db.get_bind())

    users = _seed_users(db)
    staff, classes, rooms = _seed_school(db)
    staff[STAFF_SEEDS[0][0]].user_id = users["teacher"].id
    db.flush()
    _seed_timetable(db, staff, classes, rooms)

    days = school_days(DEMO_REFERENCE_DATE, HISTORY_SCHOOL_DAYS)
    absent_counts = _seed_attendance(db, days)
    _seed_suggestions(db, users, days, absent_counts)

    audit.record(
        db,
        actor=users["admin"],
        entity_type="dataset",
        entity_id="demo-seed",
        action="seeded",
        after={"reference_date": DEMO_REFERENCE_DATE.isoformat()},
    )

    return {
        "users": len(USER_SEEDS),
        "staff": len(STAFF_SEEDS),
        "classes": len(CLASS_SEEDS),
        "rooms": len(ROOM_SEEDS),
        "students": len(CLASS_SEEDS) * STUDENTS_PER_CLASS,
        "school_days": len(days),
        "suggestions": 3,
    }


def _write_csv(path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def export_csv(db: Session, directory: Path = DATA_DIR) -> list[str]:
    """Write the current dataset to CSV fixtures and return the file names."""
    directory.mkdir(parents=True, exist_ok=True)

    staff_rows = [
        [
            member.external_id,
            member.name,
            member.email or "",
            "|".join(member.subjects),
            str(member.max_weekly_load),
        ]
        for member in db.scalars(select(Staff).order_by(Staff.external_id))
    ]
    _write_csv(
        directory / "staff.csv",
        ["staff_external_id", "name", "email", "subjects", "max_weekly_load"],
        staff_rows,
    )

    room_rows = [
        [room.external_id, room.name, str(room.capacity), "|".join(room.resources)]
        for room in db.scalars(select(Room).order_by(Room.external_id))
    ]
    _write_csv(
        directory / "rooms.csv",
        ["room_external_id", "name", "capacity", "resources"],
        room_rows,
    )

    class_rows = [
        [
            school_class.external_id,
            school_class.name,
            str(school_class.grade),
            school_class.homeroom_staff_id or "",
        ]
        for school_class in db.scalars(select(SchoolClass).order_by(SchoolClass.external_id))
    ]
    _write_csv(
        directory / "classes.csv",
        ["class_external_id", "name", "grade", "homeroom_staff_id"],
        class_rows,
    )

    student_rows: list[list[Any]] = []
    for student in db.scalars(select(Student).order_by(Student.external_id)):
        student_rows.append(
            [
                student.external_id,
                student.name,
                student.school_class.external_id if student.school_class else "",
                student.guardian_name,
                student.guardian_phone,
                student.guardian_email,
                "|".join(student.support_flags),
            ]
        )
    _write_csv(
        directory / "students.csv",
        [
            "student_external_id",
            "name",
            "class_external_id",
            "guardian_name",
            "guardian_phone",
            "guardian_email",
            "support_flags",
        ],
        student_rows,
    )

    slot_rows = [
        [
            slot.school_class.external_id,
            slot.subject,
            slot.staff.external_id,
            slot.room.external_id,
            slot.day,
            slot.start_time,
            slot.end_time,
        ]
        for slot in db.scalars(select(TimetableSlot).order_by(TimetableSlot.id))
    ]
    _write_csv(
        directory / "timetable.csv",
        [
            "class_external_id",
            "subject",
            "staff_external_id",
            "room_external_id",
            "day",
            "start_time",
            "end_time",
        ],
        slot_rows,
    )

    attendance_rows = []
    student_external_ids = {
        student.id: student.external_id for student in db.scalars(select(Student))
    }
    for record in db.scalars(
        select(AttendanceRecord).order_by(AttendanceRecord.date, AttendanceRecord.student_id)
    ):
        attendance_rows.append(
            [
                student_external_ids.get(record.student_id, ""),
                record.date.isoformat(),
                record.status,
                record.note,
            ]
        )
    _write_csv(
        directory / "attendance.csv",
        ["student_external_id", "date", "status", "note"],
        attendance_rows,
    )

    return [
        "staff.csv",
        "rooms.csv",
        "classes.csv",
        "students.csv",
        "timetable.csv",
        "attendance.csv",
    ]


def main() -> None:
    """Seed the configured database and refresh the CSV fixtures."""
    parser = argparse.ArgumentParser(description="Seed the synthetic demo dataset.")
    parser.add_argument(
        "--no-csv", action="store_true", help="Refresh the database without writing CSVs."
    )
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        counts = seed_database(db, reset=True)
        db.commit()
        files = [] if args.no_csv else export_csv(db)

    print("Seeded synthetic demo dataset:")
    for key, value in counts.items():
        print(f"  {key}: {value}")
    if files:
        print(f"  csv files: {', '.join(files)}")
    print(f"Seed timestamp: {utcnow().isoformat()}")
    print(f"Demo password for every seeded account: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
