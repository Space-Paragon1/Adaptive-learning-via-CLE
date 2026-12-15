"""Authorization: roles, session ownership, consent, CSRF and production config."""

import pytest

from app.settings import DEFAULT_SECRET_KEY, Settings

RESEARCH_ENDPOINTS = [
    ("get", "/analytics/sessions"),
    ("get", "/analytics/aggregate"),
    ("get", "/analytics/feature_correlations"),
    ("get", "/analytics/ab_results"),
    ("get", "/analytics/export/csv"),
    ("get", "/analytics/sessions/x/timeline"),
    ("get", "/experiments/x"),
]
ADMIN_ENDPOINTS = [
    ("post", "/admin/retrain"),
    ("get", "/admin/retrain/status"),
    ("get", "/admin/users"),
]


def _new_session(c, sid, telemetry=True, webcam=False):
    r = c.post("/sessions", json={"session_id": sid, "consent_telemetry": telemetry, "consent_webcam": webcam})
    assert r.status_code == 200, r.text
    return sid


@pytest.mark.parametrize("method,path", RESEARCH_ENDPOINTS + ADMIN_ENDPOINTS)
def test_anonymous_gets_401(anon_client, method, path):
    assert getattr(anon_client, method)(path).status_code == 401


@pytest.mark.parametrize("method,path", RESEARCH_ENDPOINTS + ADMIN_ENDPOINTS)
def test_student_gets_403(student_client, method, path):
    assert getattr(student_client, method)(path).status_code == 403


def test_experiment_create_requires_researcher(student_client, client):
    body = {"name": "e", "config": {"variants": {"control": {}, "adaptive": {}}}}
    assert student_client.post("/experiments", json=body).status_code == 403
    assert client.post("/experiments", json=body).status_code == 200


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_researcher_cannot_use_admin(client, method, path):
    assert getattr(client, method)(path).status_code == 403


def test_researcher_can_read_research_data(client):
    assert client.get("/analytics/aggregate").status_code == 200
    assert client.get("/analytics/export/csv").status_code == 200


def test_admin_can_use_admin_endpoints(admin_client):
    assert admin_client.get("/admin/retrain/status").status_code == 200
    assert admin_client.get("/analytics/aggregate").status_code == 200  # admin > researcher


def test_admin_grants_roles(admin_client, student_client):
    sid = student_client.user.id
    r = admin_client.put(f"/admin/users/{sid}/role", json={"role": "researcher"})
    assert r.status_code == 200 and r.json()["role"] == "researcher"
    assert student_client.get("/analytics/aggregate").status_code == 200
    assert admin_client.put(f"/admin/users/{sid}/role", json={"role": "god"}).status_code == 400


def test_admin_cannot_demote_self(admin_client):
    r = admin_client.put(f"/admin/users/{admin_client.user.id}/role", json={"role": "student"})
    assert r.status_code == 400


def test_registration_always_creates_student(anon_client):
    anon_client.post("/auth/register", json={
        "email": "x@example.com", "password": "password123", "display_name": "X", "role": "admin",
    })
    assert anon_client.get("/auth/me").json()["role"] == "student"


def test_short_password_rejected(anon_client):
    r = anon_client.post("/auth/register", json={"email": "y@example.com", "password": "short", "display_name": "Y"})
    assert r.status_code == 400


def test_cookie_is_httponly(anon_client):
    r = anon_client.post("/auth/register", json={
        "email": "z@example.com", "password": "password123", "display_name": "Z",
    })
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_logout_clears_cookie(student_client):
    assert student_client.get("/auth/me").status_code == 200
    student_client.post("/auth/logout")
    assert student_client.get("/auth/me").status_code == 401


def test_bearer_token_still_works(anon_client):
    token = anon_client.post("/auth/register", json={
        "email": "b@example.com", "password": "password123", "display_name": "B",
    }).json()["access_token"]
    anon_client.cookies.clear()
    assert anon_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


# --- session ownership -------------------------------------------------------

def test_anonymous_cannot_create_session(anon_client):
    r = anon_client.post("/sessions", json={"session_id": "s1", "consent_telemetry": True})
    assert r.status_code == 401


def test_cannot_hijack_another_users_session(make_client):
    alice, bob = make_client("student"), make_client("student")
    _new_session(alice, "alice-session")
    r = bob.post("/sessions", json={"session_id": "alice-session", "consent_telemetry": True})
    assert r.status_code == 409


@pytest.mark.parametrize("call", [
    lambda c: c.post("/events/batch", json={"session_id": "alice-s", "events": [{"ts_ms": 1, "name": "x"}]}),
    lambda c: c.post("/labels/effort", json={"session_id": "alice-s", "ts_ms": 1, "rating_1_7": 4}),
    lambda c: c.post("/webcam/batch", json={"session_id": "alice-s", "features": [{"ts_ms": 1}]}),
    lambda c: c.get("/load/alice-s?end_ts_ms=1"),
    lambda c: c.get("/problems/next/alice-s"),
    lambda c: c.post("/problems/submit", json={"session_id": "alice-s", "problem_id": "sum_two", "code": ""}),
], ids=["events", "labels", "webcam", "load", "next", "submit"])
def test_cannot_write_or_read_foreign_session(make_client, call):
    alice, bob = make_client("student"), make_client("student")
    _new_session(alice, "alice-s", webcam=True)
    assert call(bob).status_code == 404
    assert call(alice).status_code < 400


def test_admin_can_access_any_session(make_client):
    alice, admin = make_client("student"), make_client("admin")
    _new_session(alice, "alice-a")
    assert admin.get("/load/alice-a?end_ts_ms=1").status_code == 200


def test_unknown_session_is_404(student_client):
    r = student_client.post("/events/batch", json={"session_id": "nope", "events": []})
    assert r.status_code == 404


# --- consent ---------------------------------------------------------------

def test_webcam_rejected_without_consent(student_client):
    _new_session(student_client, "no-cam", webcam=False)
    r = student_client.post("/webcam/batch", json={"session_id": "no-cam", "features": [{"ts_ms": 1}]})
    assert r.status_code == 403


def test_telemetry_rejected_without_consent(student_client):
    _new_session(student_client, "no-tel", telemetry=False)
    r = student_client.post("/events/batch", json={"session_id": "no-tel", "events": [{"ts_ms": 1, "name": "x"}]})
    assert r.status_code == 403


# --- CSRF ------------------------------------------------------------------

def test_cookie_post_from_foreign_origin_rejected(student_client):
    r = student_client.post(
        "/sessions",
        json={"session_id": "csrf", "consent_telemetry": True},
        headers={"Origin": "https://evil.example"},
    )
    assert r.status_code == 403


def test_cookie_post_from_allowed_origin_ok(student_client):
    r = student_client.post(
        "/sessions",
        json={"session_id": "csrf-ok", "consent_telemetry": True},
        headers={"Origin": "http://localhost:3000"},
    )
    assert r.status_code == 200


# --- production config -------------------------------------------------------

def test_production_rejects_default_secret():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        Settings(ENV="production", SECRET_KEY=DEFAULT_SECRET_KEY).validate_for_startup()


def test_production_rejects_short_secret():
    with pytest.raises(RuntimeError):
        Settings(ENV="production", SECRET_KEY="short").validate_for_startup()


def test_production_accepts_strong_secret():
    s = Settings(ENV="production", SECRET_KEY="x" * 40, GRADER_BACKEND="runner", RUNNER_TOKEN="r" * 32,
                 ALLOWED_ORIGINS="https://tutor.example.edu")
    s.validate_for_startup()
    assert s.cookie_secure is True


def test_development_allows_default_secret():
    Settings(ENV="development").validate_for_startup()


def test_production_rejects_local_grader():
    with pytest.raises(RuntimeError, match="GRADER_BACKEND"):
        Settings(ENV="production", SECRET_KEY="x" * 40, GRADER_BACKEND="local").validate_for_startup()


def test_production_runner_needs_token():
    with pytest.raises(RuntimeError, match="RUNNER_TOKEN"):
        Settings(ENV="production", SECRET_KEY="x" * 40, GRADER_BACKEND="runner").validate_for_startup()
