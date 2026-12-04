"""CSV import validation and atomicity tests."""

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.attendance import AttendanceRecord
from app.models.imports import ImportBatch
from app.models.timetable import TimetableSlot
from app.seed import DEMO_REFERENCE_DATE

ATTENDANCE_HEADER = "student_external_id,date,status,note\n"
TIMETABLE_HEADER = (
    "class_external_id,subject,staff_external_id,room_external_id,day,start_time,end_time\n"
)

IMPORT_DATE = date(2026, 11, 28)


def _upload(
    client: TestClient,
    headers: dict[str, str],
    kind: str,
    content: str,
) -> object:
    return client.post(
        f"/api/v1/{kind}/import",
        headers=headers,
        files={"file": (f"{kind}.csv", content, "text/csv")},
    )


def test_attendance_import_accepts_valid_rows(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    content = (
        ATTENDANCE_HEADER
        + f"STU-08A01,{IMPORT_DATE.isoformat()},present,\n"
        + f"STU-08A02,{IMPORT_DATE.isoformat()},late,Arrived 15 minutes late\n"
    )

    response = _upload(client, tokens["admin"], "attendance", content)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["accepted_rows"] == 2
    assert body["rejected_rows"] == 0


def test_attendance_reimport_updates_instead_of_duplicating(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    first = ATTENDANCE_HEADER + f"STU-08A01,{IMPORT_DATE.isoformat()},present,\n"
    assert _upload(client, tokens["admin"], "attendance", first).status_code == 201

    second = ATTENDANCE_HEADER + f"STU-08A01,{IMPORT_DATE.isoformat()},absent,\n"
    response = _upload(client, tokens["admin"], "attendance", second)

    assert response.status_code == 201
    assert response.json()["updated_rows"] == 1
    assert response.json()["accepted_rows"] == 0


def test_invalid_status_rejects_the_whole_file(
    client: TestClient, tokens: dict[str, dict[str, str]], db_session: Session
) -> None:
    content = (
        ATTENDANCE_HEADER
        + f"STU-08A01,{IMPORT_DATE.isoformat()},present,\n"
        + f"STU-08A02,{IMPORT_DATE.isoformat()},sleeping,\n"
    )

    response = _upload(client, tokens["admin"], "attendance", content)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"]["errors"][0]["row"] == 3
    assert error["details"]["errors"][0]["field"] == "status"

    stored = db_session.scalar(
        select(func.count())
        .select_from(AttendanceRecord)
        .where(AttendanceRecord.date == IMPORT_DATE)
    )
    assert stored == 0

    rejected = db_session.scalar(select(ImportBatch).where(ImportBatch.status == "rejected"))
    assert rejected is not None


def test_unknown_student_is_reported_per_row(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    content = ATTENDANCE_HEADER + f"STU-9999,{IMPORT_DATE.isoformat()},present,\n"

    response = _upload(client, tokens["admin"], "attendance", content)

    assert response.status_code == 422
    detail = response.json()["error"]["details"]["errors"][0]
    assert detail["row"] == 2
    assert "Unknown student" in detail["message"]


def test_malformed_header_is_rejected(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = _upload(client, tokens["admin"], "attendance", "name,day\nA,Monday\n")

    assert response.status_code == 422
    assert response.json()["error"]["details"]["expected"][0] == "student_external_id"


def test_timetable_import_accepts_a_free_slot(
    client: TestClient, tokens: dict[str, dict[str, str]], db_session: Session
) -> None:
    content = TIMETABLE_HEADER + "CLS-08A,Library,STF-002,RM-LIB,Sunday,09:00,10:00\n"

    response = _upload(client, tokens["admin"], "timetable", content)

    assert response.status_code == 201, response.text
    assert response.json()["accepted_rows"] == 1
    assert (
        db_session.scalar(
            select(func.count()).select_from(TimetableSlot).where(TimetableSlot.day == "Sunday")
        )
        == 1
    )


def test_duplicate_timetable_slot_is_rejected(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    first = TIMETABLE_HEADER + "CLS-08A,Library,STF-002,RM-LIB,Sunday,09:00,10:00\n"
    assert _upload(client, tokens["admin"], "timetable", first).status_code == 201

    response = _upload(client, tokens["admin"], "timetable", first)

    assert response.status_code == 422
    messages = [error["message"] for error in response.json()["error"]["details"]["errors"]]
    assert any("already booked" in message for message in messages)


def test_unknown_room_is_rejected(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    content = TIMETABLE_HEADER + "CLS-08A,Art,STF-002,RM-999,Sunday,11:00,12:00\n"

    response = _upload(client, tokens["admin"], "timetable", content)

    assert response.status_code == 422
    assert "Unknown room" in response.json()["error"]["details"]["errors"][0]["message"]


def test_import_history_is_recorded(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    content = ATTENDANCE_HEADER + f"STU-08A01,{IMPORT_DATE.isoformat()},present,\n"
    _upload(client, tokens["admin"], "attendance", content)

    response = client.get("/api/v1/admin/imports", headers=tokens["admin"])

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["filename"] == "attendance.csv"
    assert body["items"][0]["accepted_rows"] == 1


def test_seeded_reference_date_matches_fixture() -> None:
    assert DEMO_REFERENCE_DATE == date(2026, 12, 4)
