"""Settings and behaviour the hosted deployment relies on (docs/DEPLOYMENT.md)."""

import pytest
from starlette.requests import Request

from app import ratelimit
from app.settings import Settings, settings

PROD = {"ENV": "production", "SECRET_KEY": "x" * 40, "GRADER_BACKEND": "runner", "RUNNER_TOKEN": "r" * 32,
        "ALLOWED_ORIGINS": "https://tutor.example.edu"}
PREVIEWS = r"^https://adaptive-tutor-[a-z0-9-]+-team\.vercel\.app$"


def _req(peer="10.0.0.1", xff=None):
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234), "method": "GET", "path": "/"})


def test_client_ip_uses_the_peer_without_trusted_proxies(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 0)
    assert ratelimit.client_ip(_req(xff="1.2.3.4")) == "10.0.0.1"


def test_client_ip_counts_trusted_hops_from_the_right(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 2)
    # Vercel sets the client, Fly's edge appends Vercel's address.
    assert ratelimit.client_ip(_req(xff="203.0.113.7, 76.76.21.1")) == "203.0.113.7"
    # A forged entry from the client sits further left and is ignored.
    assert ratelimit.client_ip(_req(xff="6.6.6.6, 203.0.113.7, 76.76.21.1")) == "203.0.113.7"
    # Too short a chain (not through the proxies): fall back to the peer.
    assert ratelimit.client_ip(_req(xff="1.2.3.4")) == "10.0.0.1"


def test_origin_regex_admits_previews_only():
    s = Settings(ALLOWED_ORIGINS="https://tutor.example.edu", ALLOWED_ORIGIN_REGEX=PREVIEWS)
    assert s.origin_allowed("https://tutor.example.edu")
    assert s.origin_allowed("https://adaptive-tutor-git-feature-x-team.vercel.app")
    assert not s.origin_allowed("https://evil.example.com")
    assert not s.origin_allowed("https://adaptive-tutor-x-team.vercel.app.evil.com")
    assert not Settings(ALLOWED_ORIGINS="https://a.example").origin_allowed("https://b.example")


def test_csrf_check_accepts_a_preview_origin(make_client, monkeypatch):
    monkeypatch.setattr(settings, "ALLOWED_ORIGIN_REGEX", PREVIEWS)
    c = make_client("student")
    ok = c.post("/sessions", json={"session_id": "dep-1"},
                headers={"Origin": "https://adaptive-tutor-git-pr-12-team.vercel.app"})
    assert ok.status_code == 200
    bad = c.post("/sessions", json={"session_id": "dep-2"}, headers={"Origin": "https://evil.example.com"})
    assert bad.status_code == 403


@pytest.mark.parametrize("extra,msg", [
    ({"ALLOWED_ORIGINS": "http://tutor.example.edu"}, "https://"),
    ({"ALLOWED_ORIGIN_REGEX": r"https://.*\.vercel\.app"}, "ALLOWED_ORIGIN_REGEX"),
    ({"ALLOWED_ORIGIN_REGEX": r"^http://.*$"}, "ALLOWED_ORIGIN_REGEX"),
])
def test_production_rejects_loose_origins(extra, msg):
    with pytest.raises(RuntimeError, match=msg):
        Settings(**{**PROD, **extra}).validate_for_startup()


def test_production_accepts_the_documented_settings():
    Settings(**PROD, ALLOWED_ORIGIN_REGEX=PREVIEWS, TRUSTED_PROXY_HOPS=2).validate_for_startup()


@pytest.mark.parametrize("url,expected", [
    ("postgres://u:p@db.internal:5432/app", "postgresql+psycopg://u:p@db.internal:5432/app"),
    ("postgresql://u:p@h/app?sslmode=require", "postgresql+psycopg://u:p@h/app?sslmode=require"),
    ("postgresql+psycopg://u:p@h/app", "postgresql+psycopg://u:p@h/app"),
    ("sqlite:///./x.db", "sqlite:///./x.db"),
])
def test_platform_database_urls_use_psycopg(url, expected):
    got = Settings(DATABASE_URL=url).DATABASE_URL
    assert got == expected
