"""Authentication endpoint tests."""

from fastapi.testclient import TestClient

from tests.conftest import DEMO_ACCOUNTS, login_headers


def test_login_returns_token_and_profile(client: TestClient, seeded: dict[str, int]) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": DEMO_ACCOUNTS["coordinator"], "password": "demo-password"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    assert body["user"]["role"] == "coordinator"
    assert body["access_token"]


def test_login_rejects_wrong_password(client: TestClient, seeded: dict[str, int]) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": DEMO_ACCOUNTS["admin"], "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["X-Request-ID"]


def test_login_unknown_email_uses_same_error(client: TestClient, seeded: dict[str, int]) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.edu", "password": "demo-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Email or password is incorrect."


def test_me_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_returns_profile(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    response = client.get("/api/v1/auth/me", headers=tokens["counselor"])

    assert response.status_code == 200
    assert response.json()["role"] == "counselor"


def test_invalid_token_is_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_deactivated_account_cannot_log_in(
    client: TestClient, tokens: dict[str, dict[str, str]], seeded: dict[str, int]
) -> None:
    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    teacher = next(user for user in users if user["email"] == DEMO_ACCOUNTS["teacher"])

    response = client.patch(
        f"/api/v1/admin/users/{teacher['id']}",
        json={"is_active": False},
        headers=tokens["admin"],
    )
    assert response.status_code == 200

    login = client.post(
        "/api/v1/auth/login",
        json={"email": DEMO_ACCOUNTS["teacher"], "password": "demo-password"},
    )
    assert login.status_code == 401


def test_login_is_available_for_every_seeded_role(
    client: TestClient, seeded: dict[str, int]
) -> None:
    for role in DEMO_ACCOUNTS:
        headers = login_headers(client, role)
        assert headers["Authorization"].startswith("Bearer ")
