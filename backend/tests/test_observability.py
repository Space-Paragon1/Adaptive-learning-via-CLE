import json
import logging

from app.observability import JsonFormatter, request_id_var
from app.settings import settings


def test_response_has_request_id(anon_client):
    r = anon_client.get("/health")
    assert len(r.headers["x-request-id"]) == 32


def test_incoming_request_id_is_reused(anon_client):
    r = anon_client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"


def test_malicious_request_id_is_replaced(anon_client):
    r = anon_client.get("/health", headers={"X-Request-ID": "bad id\nwith newline" * 10})
    assert r.headers["x-request-id"] != "bad id"
    assert " " not in r.headers["x-request-id"]


def test_metrics_use_route_templates(client):
    client.post("/sessions", json={"session_id": "metrics-s", "consent_telemetry": True})
    client.get("/load/metrics-s")
    body = client.get("/metrics").text
    assert 'route="/load/{session_id}"' in body
    assert "metrics-s" not in body  # no per-session label values
    assert "http_request_duration_seconds_bucket" in body


def test_grader_metrics_recorded(client):
    client.post("/sessions", json={"session_id": "g-s", "consent_telemetry": True})
    client.post("/problems/submit", json={"session_id": "g-s", "problem_id": "sum_two", "code": "syntax error("})
    body = client.get("/metrics").text
    assert 'grader_runs_total{backend="local",outcome="compile"}' in body


def test_metrics_token(anon_client, monkeypatch):
    monkeypatch.setattr(settings, "METRICS_TOKEN", "s3cret")
    assert anon_client.get("/metrics").status_code == 401
    assert anon_client.get("/metrics", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_json_log_line_includes_request_id():
    token = request_id_var.set("rid-1")
    try:
        record = logging.LogRecord("app", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        record.request_id = request_id_var.get()
        record.status = 200
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert line["msg"] == "hello world"
    assert line["request_id"] == "rid-1"
    assert line["status"] == 200
    assert line["level"] == "info"


def test_request_id_is_readable_cross_origin(anon_client):
    from app.settings import settings

    origin = settings.allowed_origins_list[0]
    r = anon_client.get("/health", headers={"Origin": origin})
    assert "x-request-id" in r.headers.get("access-control-expose-headers", "").lower()


def _crashing_app(message: str):
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from app import observability

    app = FastAPI()
    observability.install(app)
    # Same order as app.main: CORS wraps the request middleware.
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.get("/boom")
    def boom():
        raise RuntimeError(message)

    return app


def test_a_crash_is_a_readable_500_with_cors_headers():
    """Without CORS headers the browser hides the reply and the page can only say "Failed to fetch"."""
    from fastapi.testclient import TestClient

    c = TestClient(_crashing_app("secret internals"), raise_server_exceptions=False)
    r = c.get("/boom", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 500
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    body = r.json()
    assert body["detail"].startswith("Something went wrong on the server")
    assert "secret internals" not in body["detail"]
    assert body["request_id"] == r.headers["x-request-id"]


def test_an_old_database_gets_a_fix_hint_outside_production(monkeypatch):
    from fastapi.testclient import TestClient

    app = _crashing_app("(sqlite3.OperationalError) no such column: users.role")
    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert "alembic upgrade head" in r.json()["detail"]
    monkeypatch.setattr(settings, "ENV", "production")
    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert "alembic" not in r.json()["detail"]
