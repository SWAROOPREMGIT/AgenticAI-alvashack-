"""Approval workflow tests: state machine, audit trail, and execution."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Session

from app.models.approval import Suggestion
from app.models.audit import AuditEvent


def _pending(client: TestClient, headers: dict[str, str], suggestion_type: str) -> dict[str, Any]:
    response = client.get(
        "/api/v1/approvals",
        params={"status": "pending", "type": suggestion_type},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items, f"No pending {suggestion_type} suggestion in the seed"
    return items[0]


def _audit_count(db: Session, suggestion_id: str) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.entity_id == suggestion_id)
        )
        or 0
    )


def test_approve_records_one_audit_event(
    client: TestClient, tokens: dict[str, dict[str, str]], db_session: Session
) -> None:
    suggestion = _pending(client, tokens["counselor"], "attendance_warning")

    response = client.post(
        f"/api/v1/approvals/{suggestion['id']}/approve",
        json={"note": "Approved for counselor follow-up."},
        headers=tokens["counselor"],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved"
    assert body["decided_by"]["role"] == "counselor"
    assert body["decided_at"]
    assert [event["action"] for event in body["audit_events"]] == ["approved"]
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.entity_id == suggestion["id"])
        )
        == 1
    )


def test_double_decision_is_rejected_and_writes_no_event(
    client: TestClient, tokens: dict[str, dict[str, str]], db_session: Session
) -> None:
    suggestion = _pending(client, tokens["counselor"], "attendance_warning")
    first = client.post(
        f"/api/v1/approvals/{suggestion['id']}/approve",
        json={},
        headers=tokens["counselor"],
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/v1/approvals/{suggestion['id']}/reject",
        json={"reason": "Changed my mind."},
        headers=tokens["counselor"],
    )

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_transition"
    assert _audit_count(db_session, suggestion["id"]) == 1


def test_edit_preserves_original_payload(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    suggestion = _pending(client, tokens["counselor"], "parent_message")
    edited = {"message_body": "Edited text approved by staff."}

    response = client.post(
        f"/api/v1/approvals/{suggestion['id']}/edit",
        json={"payload": edited, "note": "Shortened for clarity."},
        headers=tokens["counselor"],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "edited"
    assert body["edited_payload"] == edited
    assert body["original_payload"] != edited
    assert body["audit_events"][-1]["action"] == "edited"


def test_reject_requires_pending_state(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    suggestion = _pending(client, tokens["counselor"], "attendance_warning")

    response = client.post(
        f"/api/v1/approvals/{suggestion['id']}/reject",
        json={"reason": "Guardian already contacted."},
        headers=tokens["counselor"],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "rejected"
    assert body["audit_events"][-1]["after"]["reason"] == "Guardian already contacted."


def test_execute_requires_approval_then_marks_drafts_sent(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    suggestion = _pending(client, tokens["counselor"], "parent_message")

    early = client.post(
        f"/api/v1/approvals/{suggestion['id']}/execute", headers=tokens["counselor"]
    )
    assert early.status_code == 409
    assert early.json()["error"]["code"] == "invalid_transition"

    approve = client.post(
        f"/api/v1/approvals/{suggestion['id']}/approve",
        json={"note": "Approved."},
        headers=tokens["counselor"],
    )
    assert approve.status_code == 200

    executed = client.post(
        f"/api/v1/approvals/{suggestion['id']}/execute", headers=tokens["coordinator"]
    )

    assert executed.status_code == 200
    body = executed.json()
    assert body["execution"]["channel"] == "mock"
    assert body["audit_event_id"]
    assert body["suggestion"]["status"] == "executed"
    assert {draft["send_status"] for draft in body["suggestion"]["message_drafts"]} == {"sent"}

    again = client.post(
        f"/api/v1/approvals/{suggestion['id']}/execute", headers=tokens["coordinator"]
    )
    assert again.status_code == 409


def test_unknown_suggestion_returns_404(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = client.post(
        "/api/v1/approvals/sug_missing/approve", json={}, headers=tokens["counselor"]
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_decision_rights_depend_on_suggestion_type(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
    db_session: Session,
) -> None:
    substitution = Suggestion(
        type="substitution",
        status="pending",
        title="Uncovered Mathematics lesson",
        summary="No teacher assigned.",
        explanation="The assigned teacher is unavailable.",
        evidence={"slot_id": "slot_demo"},
        original_payload={"slot_id": "slot_demo"},
    )
    db_session.add(substitution)
    db_session.commit()

    forbidden = client.post(
        f"/api/v1/approvals/{substitution.id}/approve", json={}, headers=tokens["counselor"]
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    allowed = client.post(
        f"/api/v1/approvals/{substitution.id}/approve", json={}, headers=tokens["coordinator"]
    )
    assert allowed.status_code == 200


def test_audit_events_cannot_be_mutated(
    client: TestClient, tokens: dict[str, dict[str, str]], db_session: Session
) -> None:
    event = db_session.scalar(select(AuditEvent))
    assert event is not None

    event.action = "tampered"
    with pytest.raises((RuntimeError, StatementError)):
        db_session.commit()
    db_session.rollback()

    delete_response = client.delete("/api/v1/audit", headers=tokens["admin"])
    assert delete_response.status_code == 405
