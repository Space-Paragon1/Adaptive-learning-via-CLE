import os

os.environ.setdefault("BCRYPT_ROUNDS", "4")
os.environ.setdefault("ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-at-least-32-bytes")

import pytest  # noqa: E402
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from tests.events import ev


class FrozenClock:
    """Server clock for tests. Starts at t=10 000 ms so fixtures can use small timestamps."""

    def __init__(self, ms: int = 10_000):
        self.ms = ms

    def __call__(self) -> int:
        return self.ms


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    c = FrozenClock()
    import app.anchor
    import app.experiments
    import app.main
    import app.routers.problems_router
    import app.routers.study_router
    import app.study
    import app.timestamps

    for mod in (app.timestamps, app.main, app.routers.problems_router, app.routers.study_router, app.study,
                app.experiments, app.anchor):
        monkeypatch.setattr(mod, "now_ms", c)
    return c


@pytest.fixture()
def test_db():
    """Create an in-memory SQLite database for each test.

    StaticPool ensures all sessions share the same connection so that
    tables created by create_all() are visible to subsequent queries
    (in-memory SQLite databases are per-connection by default).
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def make_client(test_db):
    """Factory for TestClients sharing the test DB.

    ``make_client(role)`` registers a fresh user, gives it ``role``, records full
    consent (unless ``consent=False``) and returns a client holding that user's
    auth cookie. ``make_client(None)`` is anonymous.
    """
    from app import models

    def _override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = _override_get_db
    clients: list[TestClient] = []
    counter = {"n": 0}

    def _make(role: str | None = "student", consent: bool = True) -> TestClient:
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        if role is not None:
            counter["n"] += 1
            email = f"{role}{counter['n']}@example.com"
            resp = c.post("/auth/register", json={
                "email": email, "password": "password123", "display_name": f"{role} {counter['n']}",
            })
            assert resp.status_code == 200, resp.text
            user = test_db.query(models.User).filter_by(email=email).one()
            user.role = role
            test_db.commit()
            c.user = user  # type: ignore[attr-defined]
            if consent:
                from app.consent import CONSENT_VERSION

                r = c.post("/me/consent", json={
                    "consent_version": CONSENT_VERSION, "age_confirmed": True, "participate": True,
                    "telemetry": True, "webcam": True,
                })
                assert r.status_code == 200, r.text
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
    app.dependency_overrides.clear()


@pytest.fixture()
def client(make_client):
    """A logged-in researcher: can use the tutor and read research endpoints."""
    return make_client("researcher")


@pytest.fixture()
def anon_client(make_client):
    return make_client(None)


@pytest.fixture()
def student_client(make_client):
    return make_client("student")


@pytest.fixture()
def admin_client(make_client):
    return make_client("admin")


@pytest.fixture()
def sample_session_id():
    return "test-session-001"


@pytest.fixture()
def seeded_session(client, sample_session_id):
    """Create a session and seed it with sample events."""
    # Create the session
    resp = client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": True,
    })
    assert resp.status_code == 200

    # Seed some events
    events = [
        ev("compile_error", 1000),
        ev("run_code", 2000),
        ev("keystroke_batch", 3000, pause_mean_ms=200, deletes=5, chars_typed=50),
        ev("correct_answer", 4000),
        ev("hint_open", 5000),
    ]
    resp = client.post("/events/batch", json={
        "session_id": sample_session_id,
        "events": events,
    })
    assert resp.status_code == 200
    assert resp.json()["ingested"] == 5

    return sample_session_id
