"""Consistent error envelope and request metadata tests."""

from fastapi.testclient import TestClient


def test_validation_errors_use_the_documented_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/auth/login", json={"email": "not-an-email", "password": "x"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["request_id"]
    assert any(item["field"] == "email" for item in body["error"]["details"])


def test_unknown_route_uses_the_documented_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_unsupported_method_uses_the_documented_envelope(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = client.delete("/api/v1/approvals", headers=tokens["admin"])

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_page_size_upper_bound_is_enforced(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    response = client.get("/api/v1/approvals", params={"page_size": 500}, headers=tokens["admin"])

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_request_id_is_returned_on_success(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_supplied_request_id_is_preserved(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "demo-request-id"})

    assert response.headers["X-Request-ID"] == "demo-request-id"
