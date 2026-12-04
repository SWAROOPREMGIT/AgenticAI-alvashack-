"""AI API endpoint, RBAC, and deprecation tests against the mounted app."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.school import Student

_AI_UTILITY_REQUESTS: list[tuple[str, dict[str, Any]]] = [
    ("/api/v1/ai/redact", {"text": "Anita Rao", "known_names": ["Anita Rao"]}),
    (
        "/api/v1/ai/attendance-warning/evaluate",
        {
            "student_ref": "stu_1",
            "class_ref": "cls_8a",
            "window": {"start": "2026-11-10", "end": "2026-12-04", "school_days": 15},
            "records": [{"status": "absent"}] * 4 + [{"status": "present"}] * 11,
        },
    ),
    (
        "/api/v1/ai/substitutions/rank",
        {
            "slot": {"id": "slot_1", "subject": "Mathematics", "start": "09:00"},
            "absent_staff_ref": "stf_0",
            "candidates": [],
        },
    ),
    (
        "/api/v1/ai/parent-message/draft",
        {"intent": "attendance_follow_up", "language": "en", "context": {"absences": 3}},
    ),
    ("/api/v1/ai/parent-query/triage", {"text": "My child missed the bus today."}),
    (
        "/api/v1/ai/parent-teacher/communicate",
        {"message_text": "My child was absent due to fever.", "language": "en"},
    ),
    ("/api/v1/ai/mock-send", {"body": "Draft update", "channel": "mock"}),
    (
        "/api/v1/ai/effort/estimate",
        {"items": [{"type": "attendance_review", "status": "approved"}]},
    ),
]


@pytest.mark.parametrize(("path", "payload"), _AI_UTILITY_REQUESTS)
def test_ai_utility_endpoints_require_authentication(
    client: TestClient,
    seeded: dict[str, int],
    path: str,
    payload: dict[str, Any],
) -> None:
    resp = client.post(path, json=payload)
    assert resp.status_code == 401, f"{path}: {resp.text}"
    assert resp.json()["error"]["code"] == "unauthorized"


def test_ai_utility_endpoints_enforce_role_matrix(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    teacher_forbidden = (
        "/api/v1/ai/attendance-warning/evaluate",
        "/api/v1/ai/substitutions/rank",
        "/api/v1/ai/parent-message/draft",
        "/api/v1/ai/mock-send",
        "/api/v1/ai/effort/estimate",
    )
    payload_by_path = dict(_AI_UTILITY_REQUESTS)
    for path in teacher_forbidden:
        resp = client.post(path, headers=tokens["teacher"], json=payload_by_path[path])
        assert resp.status_code == 403, f"{path}: {resp.text}"
        assert resp.json()["error"]["code"] == "forbidden"

    counselor_sub = client.post(
        "/api/v1/ai/substitutions/rank",
        headers=tokens["counselor"],
        json=payload_by_path["/api/v1/ai/substitutions/rank"],
    )
    assert counselor_sub.status_code == 403
    assert counselor_sub.json()["error"]["code"] == "forbidden"


def test_redact_and_attendance_and_substitution_and_communicate_endpoints(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    redact = client.post(
        "/api/v1/ai/redact",
        headers=tokens["teacher"],
        json={"text": "Contact Anita Rao at anita@example.com", "known_names": ["Anita Rao"]},
    )
    assert redact.status_code == 200
    assert redact.json()["applied"] is True
    assert "Anita Rao" not in redact.json()["redacted_text"]
    assert "anita@example.com" not in redact.json()["redacted_text"]

    att = client.post(
        "/api/v1/ai/attendance-warning/evaluate",
        headers=tokens["counselor"],
        json={
            "student_ref": "stu_1",
            "class_ref": "cls_8a",
            "window": {"start": "2026-11-10", "end": "2026-12-04", "school_days": 15},
            "records": [{"status": "absent"}] * 4 + [{"status": "present"}] * 11,
        },
    )
    assert att.status_code == 200
    suggestion = att.json()["suggestion"]
    assert suggestion["type"] == "attendance_warning"
    assert suggestion["evidence"]["metrics"]["absent_days"] == 4
    assert suggestion["explanation"]

    sub = client.post(
        "/api/v1/ai/substitutions/rank",
        headers=tokens["coordinator"],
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
    assert sub.status_code == 200
    assert sub.json()["suggestion"]["payload"]["recommended_staff_ref"] == "stf_a"

    comm = client.post(
        "/api/v1/ai/parent-teacher/communicate",
        headers=tokens["teacher"],
        json={
            "message_text": "My child was absent due to fever.",
            "language": "en",
            "intent": "attendance_follow_up",
            "known_names": ["Ravi Kumar"],
            "context": {"absences": 1, "window_days": 5},
        },
    )
    assert comm.status_code == 200
    body = comm.json()
    assert body["triage"]["category"] == "ATTENDANCE"
    assert body["draft"]["language"] == "en"
    assert body["safety"]["no_auto_send"] is True


def test_parent_draft_triage_and_effort_endpoints(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    draft = client.post(
        "/api/v1/ai/parent-message/draft",
        headers=tokens["counselor"],
        json={
            "intent": "attendance_follow_up",
            "language": "kn",
            "context": {"absences": 5, "window_days": 15},
            "known_names": ["Anita Rao"],
        },
    )
    assert draft.status_code == 200, draft.text
    draft_body = draft.json()["draft"]
    assert draft_body["language"] == "kn"
    assert "Anita Rao" not in draft_body["body"]
    assert draft_body["safety"]["no_auto_send"] is True

    triage = client.post(
        "/api/v1/ai/parent-query/triage",
        headers=tokens["teacher"],
        json={
            "text": "My child Ravi Kumar feels unsafe on the bus. Call +91 98765 43210.",
            "known_names": ["Ravi Kumar"],
        },
    )
    assert triage.status_code == 200, triage.text
    triage_body = triage.json()["triage"]
    assert triage_body["category"] == "SAFEGUARDING"
    assert triage_body["priority"] == "P0"
    assert triage_body["escalation"]["required"] is True
    assert "Ravi Kumar" not in triage_body["redacted_text"]
    assert "+91 98765 43210" not in triage_body["redacted_text"]

    effort = client.post(
        "/api/v1/ai/effort/estimate",
        headers=tokens["counselor"],
        json={
            "items": [
                {"type": "attendance_review", "status": "approved"},
                {"type": "parent_message_draft", "status": "executed"},
                {"type": "clash_resolution", "status": "pending"},
            ]
        },
    )
    assert effort.status_code == 200, effort.text
    metrics = effort.json()["metrics"]
    assert metrics["completed_items"] == 2
    assert metrics["estimated_minutes_saved"] == 18
    assert metrics["assumptions"]


def test_deprecated_mock_send_enforces_approval_and_emits_deprecation_header(
    client: TestClient,
    db_session: Session,
    tokens: dict[str, dict[str, str]],
) -> None:
    student = db_session.scalar(select(Student).where(Student.external_id == "STU-08A01"))
    assert student is not None

    # Direct mock-send without an approved suggestion is rejected with 409.
    without_sug = client.post(
        "/api/v1/ai/mock-send",
        headers=tokens["counselor"],
        json={"body": "Unapproved outbound message"},
    )
    assert without_sug.status_code == 409
    assert "deprecated" in without_sug.json()["error"]["message"].lower()

    # Pending suggestion also fails with 409.
    draft_resp = client.post(
        "/api/v1/parents/drafts",
        headers=tokens["counselor"],
        json={"student_id": student.id, "language": "en", "intent": "attendance_follow_up"},
    )
    assert draft_resp.status_code == 201
    suggestion_id = draft_resp.json()["suggestion_id"]

    pending_send = client.post(
        "/api/v1/ai/mock-send",
        headers=tokens["counselor"],
        json={"body": "Still pending", "suggestion_id": suggestion_id},
    )
    assert pending_send.status_code == 409

    # After human approval, deprecated endpoint delegates to approval execution.
    approve = client.post(
        f"/api/v1/approvals/{suggestion_id}/approve",
        headers=tokens["counselor"],
        json={"note": "Approved"},
    )
    assert approve.status_code == 200

    sent = client.post(
        "/api/v1/ai/mock-send",
        headers=tokens["counselor"],
        json={"body": "Approved message", "suggestion_id": suggestion_id},
    )
    assert sent.status_code == 200, sent.text
    assert sent.headers.get("Deprecation") == "true"
    assert sent.json()["deprecated"] is True
    assert sent.json()["execution_id"]
    assert sent.json()["audit_event_id"]
