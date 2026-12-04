"""AI API smoke tests.

These tests validate the AI router can be mounted without changing the
existing scaffold behavior.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.ai.router import router as ai_router


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(ai_router, prefix="/api/v1")
    return TestClient(app)


def test_redact_endpoint() -> None:
    client = _client()
    resp = client.post(
        "/api/v1/ai/redact",
        json={"text": "Contact Anita Rao at anita@example.com", "known_names": ["Anita Rao"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["applied"] is True
    assert "Anita Rao" not in body["redacted_text"]
    assert "anita@example.com" not in body["redacted_text"]


def test_attendance_warning_endpoint() -> None:
    client = _client()
    resp = client.post(
        "/api/v1/ai/attendance-warning/evaluate",
        json={
            "student_ref": "stu_1",
            "class_ref": "cls_8a",
            "window": {"start": "2026-11-10", "end": "2026-12-04", "school_days": 15},
            "records": [{"status": "absent"}] * 4 + [{"status": "present"}] * 11,
        },
    )
    assert resp.status_code == 200
    suggestion = resp.json()["suggestion"]
    assert suggestion["type"] == "attendance_warning"
    assert suggestion["evidence"]["metrics"]["absent_days"] == 4
    assert suggestion["explanation"]


def test_substitution_rank_endpoint() -> None:
    client = _client()
    resp = client.post(
        "/api/v1/ai/substitutions/rank",
        json={
            "slot": {"id": "slot_1", "subject": "Mathematics", "start": "09:00"},
            "absent_staff_ref": "stf_0",
            "candidates": [
                {
                    "staff_ref": "stf_a",
                    "staff_name": "Teacher A",
                    "is_free": True,
                    "subject_qualified": True,
                    "subjects": ["Mathematics"],
                    "current_weekly_periods": 10,
                }
            ],
        },
    )
    assert resp.status_code == 200
    suggestion = resp.json()["suggestion"]
    assert suggestion["payload"]["recommended_staff_ref"] == "stf_a"


def test_parent_teacher_communication_endpoint() -> None:
    client = _client()
    resp = client.post(
        "/api/v1/ai/parent-teacher/communicate",
        json={
            "message_text": "My child was absent due to fever.",
            "language": "en",
            "intent": "attendance_follow_up",
            "known_names": ["Ravi Kumar"],
            "context": {"absences": 1, "window_days": 5},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["triage"]["category"] == "ATTENDANCE"
    assert body["draft"]["language"] == "en"
    assert body["safety"]["no_auto_send"] is True
