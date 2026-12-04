"""Shared test fixtures using an isolated SQLite database file."""

import os
from collections.abc import Iterator
from pathlib import Path

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

TEST_DB = Path(__file__).resolve().parent / "test_school_ops.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["ENVIRONMENT"] = "development"
# Keep the suite fast. Each hash still records its own iteration count, so this
# only affects hashes created during the tests.
os.environ["PASSWORD_ITERATIONS"] = "1000"

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import DEMO_PASSWORD, DEMO_TOTP_SECRET, seed_database  # noqa: E402

DEMO_ACCOUNTS = {
    "admin": "admin@example.edu",
    "coordinator": "coordinator@example.edu",
    "counselor": "counselor@example.edu",
    "teacher": "teacher@example.edu",
}


@pytest.fixture(scope="session", autouse=True)
def database_schema() -> Iterator[None]:
    """Create the schema once for the whole test session."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    TEST_DB.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def clean_database(database_schema: None) -> Iterator[None]:
    """Empty every table before each test so cases stay independent."""
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    yield


@pytest.fixture()
def db_session() -> Iterator[Session]:
    """Provide a session bound to the test database."""
    with SessionLocal() as session:
        yield session


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Provide an HTTP client for the application.

    The context manager is deliberately not used: the app has no lifespan
    handlers, and repeatedly starting and stopping the portal thread makes the
    Windows test run intermittently stall.
    """
    yield TestClient(app)


@pytest.fixture()
def seeded(db_session: Session) -> dict[str, int]:
    """Populate the synthetic demo dataset."""
    counts = seed_database(db_session, reset=False)
    db_session.commit()
    return counts


def login_headers(client: TestClient, role: str) -> dict[str, str]:
    """Return bearer headers for a seeded demo account, completing 2FA if needed."""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": DEMO_ACCOUNTS[role], "password": DEMO_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    if body.get("mfa_required"):
        assert not body.get("enrollment_required"), "Seeded accounts should be pre-enrolled"
        code = pyotp.TOTP(DEMO_TOTP_SECRET).now()
        verify = client.post(
            "/api/v1/auth/2fa/verify",
            json={"mfa_token": body["mfa_token"], "code": code},
        )
        assert verify.status_code == 200, verify.text
        body = verify.json()

    token = body["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def tokens(seeded: dict[str, int], client: TestClient) -> dict[str, dict[str, str]]:
    """Bearer headers for each seeded role."""
    return {role: login_headers(client, role) for role in DEMO_ACCOUNTS}
