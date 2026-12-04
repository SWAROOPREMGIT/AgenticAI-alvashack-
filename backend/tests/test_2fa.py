"""TOTP two-factor enrollment, challenge, and recovery tests."""

from datetime import UTC, datetime, timedelta

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User
from app.seed import DEMO_PASSWORD, DEMO_TOTP_SECRET
from tests.conftest import DEMO_ACCOUNTS, login_headers

TEACHER = DEMO_ACCOUNTS["teacher"]
NEW_PASSWORD = "enroll-password-123"


def _login(client: TestClient, email: str, password: str) -> dict[str, object]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def _invalid_totp(secret: str) -> str:
    """Return a six-digit code that is not valid in the accepted window."""
    totp = pyotp.TOTP(secret)
    now = datetime.now(UTC)
    valid = {totp.at(now + timedelta(seconds=offset)) for offset in (-30, 0, 30)}
    for candidate in ("000000", "111111", "222222", "333333", "444444"):
        if candidate not in valid:
            return candidate
    raise AssertionError("Could not find an invalid code")


def _next_step_code(secret: str) -> str:
    """Return a code from the next step so it is not a replay of the last login."""
    return pyotp.TOTP(secret).at(datetime.now(UTC) + timedelta(seconds=30))


def _create_required_user(db_session: Session, email: str = "enroll@example.edu") -> User:
    user = User(
        name="Enrollment Tester",
        email=email,
        password_hash=hash_password(NEW_PASSWORD),
        role="counselor",
        is_active=True,
        two_factor_required=True,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _enroll(client: TestClient, email: str = "enroll@example.edu") -> tuple[str, list[str], str]:
    """Complete enrollment and return secret, recovery codes, and access token."""
    challenge = _login(client, email, NEW_PASSWORD)
    assert challenge["enrollment_required"] is True
    assert challenge["access_token"] is None

    enroll = client.post("/api/v1/auth/2fa/enroll", json={"mfa_token": challenge["mfa_token"]})
    assert enroll.status_code == 200, enroll.text
    secret = enroll.json()["secret"]

    confirm = client.post(
        "/api/v1/auth/2fa/confirm",
        json={
            "mfa_token": challenge["mfa_token"],
            "code": pyotp.TOTP(secret).now(),
        },
    )
    assert confirm.status_code == 200, confirm.text
    body = confirm.json()
    return secret, body["recovery_codes"], body["access_token"]


def test_teacher_login_returns_challenge_without_access_token(
    client: TestClient, seeded: dict[str, int]
) -> None:
    body = _login(client, TEACHER, DEMO_PASSWORD)

    assert body["mfa_required"] is True
    assert body["enrollment_required"] is False
    assert body["access_token"] is None
    assert body["mfa_token"]
    assert body["user"]["role"] == "teacher"


def test_verify_with_valid_code_returns_access_token(
    client: TestClient, seeded: dict[str, int]
) -> None:
    challenge = _login(client, TEACHER, DEMO_PASSWORD)

    response = client.post(
        "/api/v1/auth/2fa/verify",
        json={
            "mfa_token": challenge["mfa_token"],
            "code": pyotp.TOTP(DEMO_TOTP_SECRET).now(),
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["access_token"]
    assert body["mfa_required"] is False

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["role"] == "teacher"


def test_invalid_code_is_rejected_and_counted(
    client: TestClient, seeded: dict[str, int], db_session: Session
) -> None:
    challenge = _login(client, TEACHER, DEMO_PASSWORD)

    response = client.post(
        "/api/v1/auth/2fa/verify",
        json={
            "mfa_token": challenge["mfa_token"],
            "code": _invalid_totp(DEMO_TOTP_SECRET),
        },
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_code"

    db_session.expire_all()
    user = db_session.scalar(select(User).where(User.email == TEACHER))
    assert user is not None
    assert user.totp_failed_attempts == 1


def test_replayed_code_is_rejected(client: TestClient, seeded: dict[str, int]) -> None:
    code = pyotp.TOTP(DEMO_TOTP_SECRET).now()
    first_challenge = _login(client, TEACHER, DEMO_PASSWORD)
    first = client.post(
        "/api/v1/auth/2fa/verify",
        json={"mfa_token": first_challenge["mfa_token"], "code": code},
    )
    assert first.status_code == 200, first.text

    second_challenge = _login(client, TEACHER, DEMO_PASSWORD)
    replay = client.post(
        "/api/v1/auth/2fa/verify",
        json={"mfa_token": second_challenge["mfa_token"], "code": code},
    )

    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_code"


def test_enrollment_flow_returns_qr_and_recovery_codes(
    client: TestClient, seeded: dict[str, int], db_session: Session
) -> None:
    _create_required_user(db_session)

    challenge = _login(client, "enroll@example.edu", NEW_PASSWORD)
    assert challenge["enrollment_required"] is True

    enroll = client.post("/api/v1/auth/2fa/enroll", json={"mfa_token": challenge["mfa_token"]})
    assert enroll.status_code == 200, enroll.text
    material = enroll.json()
    assert material["otpauth_uri"].startswith("otpauth://totp/")
    assert material["qr_data_uri"].startswith("data:image/png;base64,")

    confirm = client.post(
        "/api/v1/auth/2fa/confirm",
        json={
            "mfa_token": challenge["mfa_token"],
            "code": pyotp.TOTP(material["secret"]).now(),
        },
    )
    assert confirm.status_code == 200, confirm.text
    body = confirm.json()
    assert body["access_token"]
    assert len(body["recovery_codes"]) == 8

    status_response = client.get(
        "/api/v1/auth/2fa/status",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert status_response.status_code == 200
    assert status_response.json()["enabled"] is True
    assert status_response.json()["required"] is True


def test_recovery_code_works_once(
    client: TestClient, seeded: dict[str, int], db_session: Session
) -> None:
    _create_required_user(db_session)
    _secret, recovery_codes, _token = _enroll(client)

    challenge = _login(client, "enroll@example.edu", NEW_PASSWORD)
    first = client.post(
        "/api/v1/auth/2fa/verify",
        json={"mfa_token": challenge["mfa_token"], "code": recovery_codes[0]},
    )
    assert first.status_code == 200, first.text

    second_challenge = _login(client, "enroll@example.edu", NEW_PASSWORD)
    reuse = client.post(
        "/api/v1/auth/2fa/verify",
        json={"mfa_token": second_challenge["mfa_token"], "code": recovery_codes[0]},
    )
    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "invalid_code"


def test_disable_requires_password_and_code(
    client: TestClient, seeded: dict[str, int], db_session: Session
) -> None:
    _create_required_user(db_session)
    _secret, recovery_codes, token = _enroll(client)
    headers = {"Authorization": f"Bearer {token}"}

    wrong_password = client.post(
        "/api/v1/auth/2fa/disable",
        json={"password": "wrong-password", "code": recovery_codes[0]},
        headers=headers,
    )
    assert wrong_password.status_code == 401
    assert wrong_password.json()["error"]["code"] == "unauthorized"

    disabled = client.post(
        "/api/v1/auth/2fa/disable",
        json={"password": NEW_PASSWORD, "code": recovery_codes[0]},
        headers=headers,
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["enabled"] is False

    after = client.get("/api/v1/auth/2fa/status", headers=headers)
    assert after.json()["enabled"] is False
    assert after.json()["required"] is True


def test_teacher_can_disable_with_next_step_code(
    client: TestClient, seeded: dict[str, int]
) -> None:
    headers = login_headers(client, "teacher")

    response = client.post(
        "/api/v1/auth/2fa/disable",
        json={
            "password": DEMO_PASSWORD,
            "code": _next_step_code(DEMO_TOTP_SECRET),
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["enabled"] is False


def test_lockout_after_repeated_failures(client: TestClient, seeded: dict[str, int]) -> None:
    challenge = _login(client, TEACHER, DEMO_PASSWORD)

    for attempt in range(5):
        response = client.post(
            "/api/v1/auth/2fa/verify",
            json={"mfa_token": challenge["mfa_token"], "code": "zzzzzz"},
        )
        assert response.status_code == 401, (attempt, response.text)

    locked = client.post(
        "/api/v1/auth/2fa/verify",
        json={"mfa_token": challenge["mfa_token"], "code": "zzzzzz"},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "too_many_attempts"


def test_admin_can_reset_two_factor(client: TestClient, tokens: dict[str, dict[str, str]]) -> None:
    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    teacher = next(user for user in users if user["email"] == TEACHER)
    assert teacher["totp_enabled"] is True

    response = client.post(
        f"/api/v1/admin/users/{teacher['id']}/2fa/reset", headers=tokens["admin"]
    )

    assert response.status_code == 200, response.text
    assert response.json()["totp_enabled"] is False
    assert response.json()["two_factor_required"] is True

    challenge = _login(client, TEACHER, DEMO_PASSWORD)
    assert challenge["enrollment_required"] is True


def test_admin_reset_writes_an_audit_event(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    teacher = next(user for user in users if user["email"] == TEACHER)

    client.post(f"/api/v1/admin/users/{teacher['id']}/2fa/reset", headers=tokens["admin"])

    events = client.get(
        "/api/v1/audit",
        params={"entity_id": teacher["id"], "action": "two_factor_reset"},
        headers=tokens["admin"],
    ).json()
    assert events["total"] == 1


def test_mfa_token_cannot_access_protected_routes(
    client: TestClient, seeded: dict[str, int]
) -> None:
    challenge = _login(client, TEACHER, DEMO_PASSWORD)

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {challenge['mfa_token']}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_access_token_cannot_be_used_as_mfa_token(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    access_token = tokens["teacher"]["Authorization"].removeprefix("Bearer ")

    response = client.post(
        "/api/v1/auth/2fa/verify",
        json={"mfa_token": access_token, "code": "zzzzzz"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_enrollment_rejects_an_account_that_is_already_enrolled(
    client: TestClient, seeded: dict[str, int]
) -> None:
    challenge = _login(client, TEACHER, DEMO_PASSWORD)

    response = client.post("/api/v1/auth/2fa/enroll", json={"mfa_token": challenge["mfa_token"]})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_confirm_lockout_persists_across_requests(
    client: TestClient, seeded: dict[str, int], db_session: Session
) -> None:
    _create_required_user(db_session)
    challenge = _login(client, "enroll@example.edu", NEW_PASSWORD)
    enroll = client.post("/api/v1/auth/2fa/enroll", json={"mfa_token": challenge["mfa_token"]})
    assert enroll.status_code == 200, enroll.text
    secret = enroll.json()["secret"]

    for attempt in range(5):
        response = client.post(
            "/api/v1/auth/2fa/confirm",
            json={"mfa_token": challenge["mfa_token"], "code": _invalid_totp(secret)},
        )
        assert response.status_code == 401, (attempt, response.text)

    locked = client.post(
        "/api/v1/auth/2fa/confirm",
        json={"mfa_token": challenge["mfa_token"], "code": pyotp.TOTP(secret).now()},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "too_many_attempts"


def test_non_admin_cannot_reset_two_factor(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    teacher = next(user for user in users if user["email"] == TEACHER)

    for role in ("coordinator", "counselor", "teacher"):
        response = client.post(
            f"/api/v1/admin/users/{teacher['id']}/2fa/reset",
            headers=tokens[role],
        )
        assert response.status_code == 403, role
        assert response.json()["error"]["code"] == "forbidden"


def test_admin_can_require_two_factor_on_create_and_update(
    client: TestClient, tokens: dict[str, dict[str, str]]
) -> None:
    created = client.post(
        "/api/v1/admin/users",
        json={
            "name": "Required Counselor",
            "email": "required.counselor@example.edu",
            "password": NEW_PASSWORD,
            "role": "counselor",
            "two_factor_required": True,
        },
        headers=tokens["admin"],
    )
    assert created.status_code == 201, created.text
    assert created.json()["two_factor_required"] is True

    challenge = _login(client, "required.counselor@example.edu", NEW_PASSWORD)
    assert challenge["mfa_required"] is True
    assert challenge["enrollment_required"] is True

    users = client.get("/api/v1/admin/users", headers=tokens["admin"]).json()
    coordinator = next(user for user in users if user["role"] == "coordinator")
    updated = client.patch(
        f"/api/v1/admin/users/{coordinator['id']}",
        json={"two_factor_required": True},
        headers=tokens["admin"],
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["two_factor_required"] is True

    coord_challenge = _login(client, DEMO_ACCOUNTS["coordinator"], DEMO_PASSWORD)
    assert coord_challenge["mfa_required"] is True
    assert coord_challenge["enrollment_required"] is True
