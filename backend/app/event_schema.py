"""Versioned telemetry event schema.

Every event the client may send is listed here with a strict payload model.
Unknown event names, unknown payload keys and out-of-range values are
rejected per event (the rest of the batch is kept), so nothing that wasn't
designed in — such as the code itself, or free text — ends up in the
research data by accident.

Versioning: a batch says which ``schema_version`` it follows. The current
version is validated strictly. Version 1 (clients from before this module,
which sent no version) is accepted for the event names it had, with
payloads checked against the same models but unknown keys dropped instead of
rejected. Bump EVENT_SCHEMA_VERSION when an event's meaning changes, keep the
old version readable, and record what changed in CHANGES below.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

EVENT_SCHEMA_VERSION = 3
SUPPORTED_VERSIONS = (1, 2, 3)

CHANGES = {
    1: "Original events: session_start, keystroke_batch, run_code, compile_error, runtime_error, "
       "test_fail, correct_answer, wrong_answer, hint_open, effort_rating, consent_webcam_changed.",
    2: "Strict payloads. keystroke_batch adds inter-key interval stats; run_code adds "
       "changed_since_last_run; errors add error_type. New: problem_start, first_keystroke, "
       "idle, visibility_change.",
    3: "New: edit_progress (edit-distance trajectory) and problem_reread (going back to the problem text).",
}

ProblemId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")]
Ms = Annotated[float, Field(ge=0, le=24 * 3600 * 1000)]
Count = Annotated[int, Field(ge=0, le=1_000_000)]
Mode = Literal["local", "submit"]
# A JavaScript error class name such as "TypeError" — never the message, which can echo code.
ErrorType = Annotated[str, Field(max_length=40, pattern=r"^[A-Za-z]*$")]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SessionStart(Payload):
    consent_webcam: bool = False


class ProblemStart(Payload):
    problem_id: ProblemId
    difficulty: Annotated[int, Field(ge=1, le=5)] | None = None


class KeystrokeBatch(Payload):
    chars_typed: Count
    deletes: Count
    pause_mean_ms: Ms = 0
    # Inter-key intervals (ms) between edits in this batch; gaps at or above
    # the idle threshold are reported as `idle` events instead.
    iki_count: Count = 0
    iki_mean_ms: Ms = 0
    iki_median_ms: Ms = 0
    iki_p90_ms: Ms = 0
    iki_max_ms: Ms = 0
    # Intervals of 2s or more: a pause to think, not a typing rhythm.
    long_pauses: Count = 0
    problem_id: ProblemId | None = None


class FirstKeystroke(Payload):
    problem_id: ProblemId
    latency_ms: Ms


class RunCode(Payload):
    problem_id: ProblemId
    code_len: Count
    mode: Mode
    changed_since_last_run: bool | None = None


class CodeError(Payload):
    problem_id: ProblemId
    mode: Mode
    timeout: bool = False
    error_type: ErrorType | None = None


class TestFail(Payload):
    problem_id: ProblemId
    passed: Count
    total: Count


class Answer(Payload):
    problem_id: ProblemId
    tests_passed: Count
    tests_total: Count


class HintOpen(Payload):
    hint_id: Annotated[str, Field(min_length=1, max_length=64)]
    problem_id: ProblemId | None = None


class EffortRating(Payload):
    rating_1_7: Annotated[int, Field(ge=1, le=7)]


class ConsentWebcamChanged(Payload):
    enabled: bool


class Idle(Payload):
    duration_ms: Ms


class VisibilityChange(Payload):
    state: Literal["hidden", "visible"]
    # On "visible": how long the tab was hidden.
    hidden_ms: Ms | None = None


class EditProgress(Payload):
    """A snapshot of how the code is changing, sent every few seconds while it changes. Never the code."""
    problem_id: ProblemId
    code_len: Count
    # Levenshtein distance (characters) from the previous snapshot and from the starter code.
    edit_distance_from_last: Count
    edit_distance_from_start: Count


class ProblemReread(Payload):
    """Going back to the problem text after starting to code."""
    problem_id: ProblemId
    via: Literal["pointer", "scroll"]
    dwell_ms: Ms | None = None


EVENTS: dict[str, type[Payload]] = {
    "session_start": SessionStart,
    "problem_start": ProblemStart,
    "keystroke_batch": KeystrokeBatch,
    "first_keystroke": FirstKeystroke,
    "run_code": RunCode,
    "compile_error": CodeError,
    "runtime_error": CodeError,
    "test_fail": TestFail,
    "correct_answer": Answer,
    "wrong_answer": Answer,
    "hint_open": HintOpen,
    "effort_rating": EffortRating,
    "consent_webcam_changed": ConsentWebcamChanged,
    "idle": Idle,
    "visibility_change": VisibilityChange,
    "edit_progress": EditProgress,
    "problem_reread": ProblemReread,
}

# Events each schema version added (version 1's are V1_EVENTS below).
ADDED_IN = {
    2: frozenset({"problem_start", "first_keystroke", "idle", "visibility_change"}),
    3: frozenset({"edit_progress", "problem_reread"}),
}

V1_EVENTS = frozenset({
    "session_start", "keystroke_batch", "run_code", "compile_error", "runtime_error", "test_fail",
    "correct_answer", "wrong_answer", "hint_open", "effort_rating", "consent_webcam_changed",
})


class EventRejected(ValueError):
    pass


def validate_event(name: str, payload: dict, version: int) -> dict:
    """The normalized payload for one event, or EventRejected with a short reason."""
    if version not in SUPPORTED_VERSIONS:
        raise EventRejected(f"unsupported schema_version {version}")
    newer = frozenset().union(*(names for v, names in ADDED_IN.items() if v > version))
    allowed = {k: m for k, m in EVENTS.items() if k not in newer}
    model = allowed.get(name)
    if model is None:
        raise EventRejected(f"unknown event {name!r}")
    if version < 2:
        payload = {k: v for k, v in payload.items() if k in model.model_fields}
    try:
        parsed = model.model_validate(payload)
    except ValidationError as e:
        first = e.errors()[0]
        loc = ".".join(str(p) for p in first["loc"]) or "payload"
        raise EventRejected(f"{name}.{loc}: {first['msg']}") from None
    return parsed.model_dump(exclude_none=True)


def describe() -> dict:
    """The schema as JSON Schema, for documentation and client checks."""
    return {
        "version": EVENT_SCHEMA_VERSION,
        "supported_versions": list(SUPPORTED_VERSIONS),
        "changes": CHANGES,
        "events": {name: model.model_json_schema() for name, model in EVENTS.items()},
    }
