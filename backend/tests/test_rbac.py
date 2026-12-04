"""Role-based access control tests."""

from fastapi.testclient import TestClient


def test_unauthenticated_requests_are_rejected(client: TestClient, seeded: dict[str, int]) -> None:
    for path in (
        "/api/v1/approvals",
        "/api/v1/attendance/records",
        "/api/v1/timetable/slots",
        "/api/v1/resources/rooms",
        "/api/v1/audit",
        "/api/v1/admin/users",
    ):
        response = client.get(path)
        assert response.status_code == 401, path


def test_teacher_only_sees_assigned_suggestions(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = client.get("/api/v1/approvals", headers=tokens["teacher"])

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_teacher_cannot_view_unassigned_detail(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    listing = client.get(
        "/api/v1/approvals", params={"type": "attendance_warning"}, headers=tokens["admin"]
    ).json()
    suggestion_id = listing["items"][0]["id"]

    response = client.get(f"/api/v1/approvals/{suggestion_id}", headers=tokens["teacher"])

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_teacher_cannot_approve(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    listing = client.get(
        "/api/v1/approvals", params={"type": "attendance_warning"}, headers=tokens["admin"]
    ).json()
    suggestion_id = listing["items"][0]["id"]

    response = client.post(
        f"/api/v1/approvals/{suggestion_id}/approve", json={}, headers=tokens["teacher"]
    )

    assert response.status_code == 403


def test_attendance_records_are_hidden_from_teachers(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = client.get("/api/v1/attendance/records", headers=tokens["teacher"])

    assert response.status_code == 403


def test_imports_require_admin(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    csv_content = "student_external_id,date,status,note\nSTU-08A01,2026-12-05,present,\n"

    for role in ("coordinator", "counselor", "teacher"):
        response = client.post(
            "/api/v1/attendance/import",
            headers=tokens[role],
            files={"file": ("attendance.csv", csv_content, "text/csv")},
        )
        assert response.status_code == 403, role


def test_audit_log_access_is_role_limited(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    assert client.get("/api/v1/audit", headers=tokens["teacher"]).status_code == 403
    assert client.get("/api/v1/audit", headers=tokens["admin"]).status_code == 200

    counselor_log = client.get("/api/v1/audit", headers=tokens["counselor"])
    assert counselor_log.status_code == 200
    assert counselor_log.json()["total"] == 0


def test_user_administration_requires_admin(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    for role in ("coordinator", "counselor", "teacher"):
        response = client.get("/api/v1/admin/users", headers=tokens[role])
        assert response.status_code == 403, role


def test_teacher_sees_only_their_timetable(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    teacher_slots = client.get("/api/v1/timetable/slots", headers=tokens["teacher"])
    admin_slots = client.get("/api/v1/timetable/slots", headers=tokens["admin"])

    assert teacher_slots.status_code == 200
    assert admin_slots.status_code == 200
    teacher_items = teacher_slots.json()["items"]
    assert teacher_items
    assert {item["staff"]["external_id"] for item in teacher_items} == {"STF-001"}
    assert teacher_slots.json()["total"] < admin_slots.json()["total"]
    assert admin_slots.json()["total"] == 90
