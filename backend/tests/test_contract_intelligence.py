"""Integration tests for documented intelligence API contract endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.school import Staff, Student
from app.models.timetable import TimetableSlot


def test_attendance_warnings_list_and_detail_contract(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    assert client.get("/api/v1/attendance/warnings").status_code == 401
    assert (
        client.get("/api/v1/attendance/warnings", headers=tokens["teacher"]).status_code == 403
    )

    listed = client.get("/api/v1/attendance/warnings", headers=tokens["counselor"])
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total"] >= 2
    warning_id = body["items"][0]["id"]

    detail = client.get(f"/api/v1/attendance/warnings/{warning_id}", headers=tokens["counselor"])
    assert detail.status_code == 200, detail.text
    assert detail.json()["evidence"]
    assert detail.json()["explanation"]


def test_substitutions_candidates_and_suggest_contract(
    client: TestClient,
    db_session: Session,
    tokens: dict[str, dict[str, str]],
) -> None:
    slot = db_session.scalar(select(TimetableSlot).where(TimetableSlot.subject == "Mathematics"))
    assert slot is not None

    spare = Staff(
        external_id="STF-098",
        name="Substitute Math Expert",
        email="sub98@example.edu",
        subjects=["Mathematics"],
        max_weekly_load=30,
    )
    db_session.add(spare)
    db_session.commit()

    assert (
        client.get(
            f"/api/v1/substitutions/{slot.id}/candidates",
            headers=tokens["counselor"],
        ).status_code
        == 403
    )

    cands = client.get(
        f"/api/v1/substitutions/{slot.id}/candidates",
        headers=tokens["coordinator"],
    )
    assert cands.status_code == 200, cands.text
    cands_body = cands.json()
    assert cands_body["slot_id"] == slot.id
    assert cands_body["recommended_staff_ref"] == "STF-098"
    top = cands_body["candidates"][0]
    assert top["staff_ref"] == "STF-098"
    assert 0 <= top["total_score"] <= 1
    assert set(top["components"]) == {"free_period", "subject_match", "workload_fairness"}
    assert top["explanation"]

    suggested = client.post(
        f"/api/v1/substitutions/{slot.id}/suggest",
        headers=tokens["coordinator"],
    )
    assert suggested.status_code == 201, suggested.text
    sug_body = suggested.json()
    assert sug_body["type"] == "substitution"
    assert sug_body["status"] == "pending"
    assert sug_body["original_payload"]["recommended_staff_ref"] == "STF-098"


def test_resource_clashes_detect_seeded_overlap_and_create_suggestion(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    assert (
        client.get("/api/v1/resources/clashes", headers=tokens["counselor"]).status_code == 403
    )

    clashes = client.get("/api/v1/resources/clashes", headers=tokens["coordinator"])
    assert clashes.status_code == 200, clashes.text
    body = clashes.json()
    assert body["total"] >= 1
    room_clash = next(c for c in body["items"] if c["kind"] == "room")
    assert room_clash["entity_ref"] == "RM-08A"
    assert room_clash["resolution_options"]

    created = client.post(
        f"/api/v1/resources/clashes/{room_clash['id']}/suggest",
        headers=tokens["coordinator"],
    )
    assert created.status_code == 201, created.text
    sug = created.json()
    assert sug["type"] == "resource_clash"
    assert sug["status"] == "pending"
    assert sug["explanation"]


def test_parent_drafts_require_approval_before_mock_send_and_queries_triage(
    client: TestClient,
    db_session: Session,
    tokens: dict[str, dict[str, str]],
) -> None:
    student = db_session.scalar(select(Student).where(Student.external_id == "STU-08A01"))
    assert student is not None

    # Create trilingual draft (Kannada).
    draft_resp = client.post(
        "/api/v1/parents/drafts",
        headers=tokens["counselor"],
        json={
            "student_id": student.id,
            "language": "kn",
            "intent": "attendance_follow_up",
            "context": {"absences": 6, "window_days": 15},
        },
    )
    assert draft_resp.status_code == 201, draft_resp.text
    draft = draft_resp.json()
    assert draft["language"] == "kn"
    assert draft["redaction_applied"] is True
    assert draft["review_status"] == "draft"
    assert draft["translation_review_status"] == "unreviewed"

    fetched = client.get(f"/api/v1/parents/drafts/{draft['id']}", headers=tokens["counselor"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["review_status"] == "draft"

    # Cannot send before approval.
    premature_send = client.post(
        f"/api/v1/parents/drafts/{draft['id']}/send",
        headers=tokens["counselor"],
    )
    assert premature_send.status_code == 409

    # Teacher cannot send even after approval.
    approved = client.post(
        f"/api/v1/approvals/{draft['suggestion_id']}/approve",
        headers=tokens["counselor"],
        json={"note": "Approved after staff review."},
    )
    assert approved.status_code == 200
    assert (
        client.post(
            f"/api/v1/parents/drafts/{draft['id']}/send",
            headers=tokens["teacher"],
        ).status_code
        == 403
    )

    sent = client.post(
        f"/api/v1/parents/drafts/{draft['id']}/send",
        headers=tokens["counselor"],
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["review_status"] == "sent"
    assert sent.json()["channel"] == "mock"

    # Parent query triage submit & list with PII redaction check.
    query_resp = client.post(
        "/api/v1/parents/queries",
        headers=tokens["teacher"],
        json={
            "student_id": student.id,
            "language": "en",
            "text": (
                f"I am {student.guardian_name}, {student.name} missed the school bus. "
                f"Call {student.guardian_phone}."
            ),
        },
    )
    assert query_resp.status_code == 201, query_resp.text
    q_body = query_resp.json()
    assert q_body["type"] == "parent_query_triage"
    assert q_body["original_payload"]["category"] == "TRANSPORT"
    redacted_query = q_body["original_payload"]["redacted_query"]
    assert student.name not in redacted_query
    assert student.guardian_name not in redacted_query
    assert student.guardian_phone not in redacted_query

    listed_queries = client.get(
        "/api/v1/parents/queries?category=TRANSPORT&owner=coordinator",
        headers=tokens["coordinator"],
    )
    assert listed_queries.status_code == 200, listed_queries.text
    assert listed_queries.json()["total"] >= 1


def test_daily_digest_returns_ranked_today_and_preview(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    assert client.get("/api/v1/digest", headers=tokens["teacher"]).status_code == 403

    digest = client.get("/api/v1/digest?date=2026-12-04", headers=tokens["coordinator"])
    assert digest.status_code == 200, digest.text
    body = digest.json()
    assert body["date"] == "2026-12-04"
    assert len(body["today"]) >= 1
    assert body["today"][0]["rank"] == 1
    assert len(body["today"][0]["reasons"]) >= 1
    assert len(body["today"]) <= 10
    assert len(body["preview"]) <= 5
