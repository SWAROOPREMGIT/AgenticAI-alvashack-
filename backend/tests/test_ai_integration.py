"""DB-backed integration tests for mounted AI endpoints and approval flow."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider
from app.models.approval import MessageDraft, Suggestion
from app.models.school import Staff, Student
from app.models.timetable import TimetableSlot


class _SpyProvider(LLMProvider):
    """Test provider capturing outbound prompts/contexts to verify PII redaction."""

    name = "spy-provider"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def generate(self, prompt: str, *, context: dict[str, Any] | None = None) -> str:
        self.calls.append({"prompt": prompt, "context": context or {}})
        return "Dear parent, please contact the school office regarding your child's update."


def test_attendance_warning_evaluate_and_create_integrates_with_approvals_and_redaction(
    client: TestClient,
    db_session: Session,
    tokens: dict[str, dict[str, str]],
    monkeypatch: Any,
) -> None:
    spy = _SpyProvider()
    monkeypatch.setattr("app.ai.router.get_provider", lambda: spy)

    student = db_session.scalar(select(Student).where(Student.external_id == "STU-08A01"))
    assert student is not None

    # Teacher cannot evaluate-and-create attendance warnings.
    forbidden = client.post(
        "/api/v1/ai/attendance-warning/evaluate-and-create",
        headers=tokens["teacher"],
        json={
            "student_id": student.id,
            "date_from": "2026-10-20",
            "date_to": "2026-12-04",
            "use_provider": True,
        },
    )
    assert forbidden.status_code == 403

    # Counselor evaluates and creates a pending suggestion + unreviewed MessageDraft.
    resp = client.post(
        "/api/v1/ai/attendance-warning/evaluate-and-create",
        headers=tokens["counselor"],
        json={
            "student_id": student.id,
            "date_from": "2026-10-20",
            "date_to": "2026-12-04",
            "use_provider": True,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "pending"
    assert body["suggestion_id"]
    assert body["message_draft_id"]

    draft = db_session.get(MessageDraft, body["message_draft_id"])
    assert draft is not None
    assert draft.send_status == "draft"
    assert draft.translation_review_status == "unreviewed"

    # Provider must never receive raw student or guardian PII.
    assert spy.calls
    outbound = str(spy.calls)
    assert student.name not in outbound
    assert student.guardian_name not in outbound
    assert student.guardian_phone not in outbound
    assert student.guardian_email not in outbound

    # Approve and execute through the shared Task 1 approval workflow.
    approved = client.post(
        f"/api/v1/approvals/{body['suggestion_id']}/approve",
        headers=tokens["counselor"],
        json={"note": "Verified with homeroom teacher."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    executed = client.post(
        f"/api/v1/approvals/{body['suggestion_id']}/execute",
        headers=tokens["counselor"],
    )
    assert executed.status_code == 200, executed.text
    assert executed.json()["suggestion"]["status"] == "executed"

    db_session.expire_all()
    refreshed_draft = db_session.get(MessageDraft, body["message_draft_id"])
    assert refreshed_draft is not None
    assert refreshed_draft.send_status == "sent"


def test_substitution_suggest_and_create_ranks_eligible_and_handles_no_candidate(
    client: TestClient,
    db_session: Session,
    tokens: dict[str, dict[str, str]],
) -> None:
    slot = db_session.scalar(select(TimetableSlot).where(TimetableSlot.subject == "Mathematics"))
    assert slot is not None

    # Counselor cannot create substitution suggestions.
    forbidden = client.post(
        "/api/v1/ai/substitutions/suggest-and-create",
        headers=tokens["counselor"],
        json={"slot_id": slot.id},
    )
    assert forbidden.status_code == 403

    # Only one Mathematics teacher is seeded (the absent teacher), so none are eligible.
    no_cand = client.post(
        "/api/v1/ai/substitutions/suggest-and-create",
        headers=tokens["coordinator"],
        json={"slot_id": slot.id},
    )
    assert no_cand.status_code == 200, no_cand.text
    no_cand_body = no_cand.json()
    assert no_cand_body["status"] == "pending"
    assert no_cand_body["recommended_staff_ref"] is None

    # Add a free, subject-qualified Mathematics teacher and verify deterministic selection.
    spare_teacher = Staff(
        external_id="STF-099",
        name="Substitute Math Teacher",
        email="submath@example.edu",
        subjects=["Mathematics"],
        max_weekly_load=30,
    )
    db_session.add(spare_teacher)
    db_session.commit()

    matched = client.post(
        "/api/v1/ai/substitutions/suggest-and-create",
        headers=tokens["coordinator"],
        json={"slot_id": slot.id},
    )
    assert matched.status_code == 200, matched.text
    matched_body = matched.json()
    assert matched_body["status"] == "pending"
    assert matched_body["recommended_staff_ref"] == "STF-099"

    approved = client.post(
        f"/api/v1/approvals/{matched_body['suggestion_id']}/approve",
        headers=tokens["coordinator"],
        json={"note": "Confirmed substitute availability."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"


def test_parent_teacher_communicate_and_create_enforces_redaction_and_approval_rbac(
    client: TestClient,
    db_session: Session,
    tokens: dict[str, dict[str, str]],
    monkeypatch: Any,
) -> None:
    spy = _SpyProvider()
    monkeypatch.setattr("app.ai.router.get_provider", lambda: spy)

    student = db_session.scalar(select(Student).where(Student.external_id == "STU-08A02"))
    assert student is not None

    # Teacher may initiate a pending communication review item (no auto-send).
    created = client.post(
        "/api/v1/ai/parent-teacher/communicate-and-create",
        headers=tokens["teacher"],
        json={
            "student_id": student.id,
            "language": "kn",
            "intent": "attendance_follow_up",
            "message_text": (
                f"Hello, I am {student.guardian_name} calling about {student.name}. "
                f"Please reach me at {student.guardian_phone} or {student.guardian_email}."
            ),
            "use_provider": True,
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["status"] == "pending"
    assert body["human_approval_required"] is True
    assert body["no_auto_send"] is True

    triage_sug = db_session.get(Suggestion, body["triage_suggestion_id"])
    msg_sug = db_session.get(Suggestion, body["message_suggestion_id"])
    draft = db_session.get(MessageDraft, body["message_draft_id"])
    assert triage_sug is not None
    assert msg_sug is not None
    assert draft is not None
    assert draft.language == "kn"
    assert draft.send_status == "draft"
    assert draft.translation_review_status == "unreviewed"

    # Stored triage payload and outbound provider call must not contain raw PII.
    redacted_query = triage_sug.original_payload["redacted_query"]
    outbound = str(spy.calls)
    for raw_pii in (
        student.name,
        student.guardian_name,
        student.guardian_phone,
        student.guardian_email,
    ):
        assert raw_pii not in redacted_query
        assert raw_pii not in outbound

    # Teacher cannot approve their own parent message suggestion; counselor can.
    teacher_approve = client.post(
        f"/api/v1/approvals/{body['message_suggestion_id']}/approve",
        headers=tokens["teacher"],
        json={"note": "Trying to self-approve"},
    )
    assert teacher_approve.status_code == 403

    counselor_approve = client.post(
        f"/api/v1/approvals/{body['message_suggestion_id']}/approve",
        headers=tokens["counselor"],
        json={"note": "Approved for mock send."},
    )
    assert counselor_approve.status_code == 200, counselor_approve.text
    assert counselor_approve.json()["status"] == "approved"
