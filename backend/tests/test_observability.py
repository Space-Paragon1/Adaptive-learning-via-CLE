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
