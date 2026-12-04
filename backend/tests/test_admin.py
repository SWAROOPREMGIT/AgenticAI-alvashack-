"""User administration and demo seed endpoint tests."""

from fastapi.testclient import TestClient

from app.core.config import settings


def test_admin_lists_seeded_users(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    response = client.get("/api/v1/admin/users", headers=tokens["admin"])

    assert response.status_code == 200
    users = response.json()
    assert len(users) == 4
    assert {user["role"] for user in users} == {
        "admin",
        "coordinator",
        "counselor",
        "teacher",
    }
    assert all("password_hash" not in user for user in users)


def test_admin_creates_user_and_rejects_duplicates(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    payload = {
        "name": "Second Counselor",
        "email": "counselor2@example.edu",
        "password": "another-demo-password",
        "role": "counselor",
    }

    created = client.post("/api/v1/admin/users", json=payload, headers=tokens["admin"])
    assert created.status_code == 201
    assert created.json()["email"] == "counselor2@example.edu"

    duplicate = client.post("/api/v1/admin/users", json=payload, headers=tokens["admin"])
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "counselor2@example.edu", "password": "another-demo-password"},
    )
    assert login.status_code == 200


def test_admin_cannot_deactivate_self(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    admin = next(user for user in users if user["role"] == "admin")

    response = client.patch(
        f"/api/v1/admin/users/{admin['id']}",
        json={"is_active": False},
        headers=tokens["admin"],
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_role_change_is_recorded_in_the_audit_log(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    coordinator = next(user for user in users if user["role"] == "coordinator")

    response = client.patch(
        f"/api/v1/admin/users/{coordinator['id']}",
        json={"role": "teacher"},
        headers=tokens["admin"],
    )
    assert response.status_code == 200
    assert response.json()["role"] == "teacher"

    events = client.get(
        "/api/v1/audit",
        params={"entity_id": coordinator["id"]},
        headers=tokens["admin"],
    ).json()
    assert events["items"][0]["action"] == "updated"
    assert events["items"][0]["after"]["role"] == "teacher"


def test_seed_endpoint_rebuilds_demo_data(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = client.post("/api/v1/admin/seed", headers=tokens["admin"])

    assert response.status_code == 200
    counts = response.json()
    assert counts["students"] == 30
    assert counts["suggestions"] == 3

    users = client.get("/api/v1/admin/users", headers=tokens["admin"])
    assert users.status_code == 200
    assert len(users.json()) == 4


def test_seed_endpoint_is_disabled_outside_development(
    client: TestClient, tokens: dict[str, dict[str, str]], monkeypatch: object
) -> None:
    monkeypatch.setattr(settings, "environment", "production")

    response = client.post("/api/v1/admin/seed", headers=tokens["admin"])

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
