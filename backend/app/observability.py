"""Logging, request IDs, metrics and error reporting.

* Logs are JSON lines (LOG_FORMAT=json, the default) carrying the request id.
* Every response has an X-Request-ID header; an incoming one is reused if sane.
* /metrics serves Prometheus metrics. Set METRICS_TOKEN to require
  ``Authorization: Bearer <token>``.
* Sentry is enabled when SENTRY_DSN is set.
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import time
import uuid

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from .settings import settings

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
_REQUEST_ID_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

logger = logging.getLogger("app")
access_logger = logging.getLogger("app.access")

# --- metrics ---------------------------------------------------------------

HTTP_REQUESTS = Counter(
    "http_requests_total", "HTTP requests", ["method", "route", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency", ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 1.5, 2.5, 5, 10),
)
GRADER_RUNS = Counter(
    "grader_runs_total", "Submissions graded", ["backend", "outcome"]
)
GRADER_LATENCY = Histogram(
    "grader_duration_seconds", "Time to grade one submission", ["backend"],
    buckets=(0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5, 10),
)

EVENTS_REJECTED = Counter(
    "telemetry_events_rejected_total", "Telemetry events dropped by schema or timestamp checks"
)


def observe_grading(backend: str, outcome: str, seconds: float) -> None:
    GRADER_RUNS.labels(backend=backend, outcome=outcome).inc()
    GRADER_LATENCY.labels(backend=backend).observe(seconds)


# --- logging -----------------------------------------------------------------

class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    _EXTRA = ("request_id", "method", "route", "path", "status", "duration_ms", "user_id")

    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + f".{int(record.msecs):03d}Z",
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in self._EXTRA:
            val = getattr(record, key, None)
            if val is not None:
                out[key] = val
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(_RequestIdFilter())
    if settings.LOG_FORMAT.lower() == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"))
    root = logging.getLogger("app")
    root.handlers[:] = [handler]
    root.setLevel(settings.LOG_LEVEL.upper())
    root.propagate = False


def configure_sentry() -> bool:
    if not settings.SENTRY_DSN:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENV,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,  # research data: never ship request bodies or user info
    )
    return True


# --- middleware --------------------------------------------------------------

def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _REQUEST_ID_OK.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        except Exception:
            logger.exception("unhandled error", extra={"path": request.url.path})
            raise
        finally:
            elapsed = time.perf_counter() - start
            route = _route_template(request)
            if route != "/metrics":
                HTTP_REQUESTS.labels(request.method, route, str(status)).inc()
                HTTP_LATENCY.labels(request.method, route).observe(elapsed)
                ms = round(elapsed * 1000, 1)
                access_logger.info(
                    "%s %s -> %s (%.1f ms)", request.method, route, status, ms,
                    extra={"method": request.method, "route": route, "status": status,
                           "duration_ms": round(elapsed * 1000, 1)},
                )
            request_id_var.reset(token)

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request) -> Response:
        expected = f"Bearer {settings.METRICS_TOKEN}"
        if settings.METRICS_TOKEN and request.headers.get("authorization") != expected:
            raise HTTPException(status_code=401, detail="Bad metrics token")
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
