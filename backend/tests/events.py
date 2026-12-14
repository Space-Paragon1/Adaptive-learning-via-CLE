"""Valid telemetry events for tests (see app/event_schema.py)."""

DEFAULT_PAYLOADS: dict[str, dict] = {
    "session_start": {},
    "problem_start": {"problem_id": "sum_two", "difficulty": 1},
    "keystroke_batch": {"chars_typed": 10, "deletes": 0, "pause_mean_ms": 150},
    "first_keystroke": {"problem_id": "sum_two", "latency_ms": 4000},
    "run_code": {"problem_id": "sum_two", "code_len": 40, "mode": "local"},
    "compile_error": {"problem_id": "sum_two", "mode": "local"},
    "runtime_error": {"problem_id": "sum_two", "mode": "local"},
    "test_fail": {"problem_id": "sum_two", "passed": 1, "total": 3},
    "correct_answer": {"problem_id": "sum_two", "tests_passed": 3, "tests_total": 3},
    "wrong_answer": {"problem_id": "sum_two", "tests_passed": 1, "tests_total": 3},
    "hint_open": {"hint_id": "h1"},
    "effort_rating": {"rating_1_7": 4},
    "consent_webcam_changed": {"enabled": True},
    "idle": {"duration_ms": 45_000},
    "visibility_change": {"state": "hidden"},
    "edit_progress": {"problem_id": "sum_two", "code_len": 60, "edit_distance_from_last": 12,
                      "edit_distance_from_start": 30},
    "problem_reread": {"problem_id": "sum_two", "via": "pointer", "dwell_ms": 2500},
}


def ev(name: str, ts_ms: int, **payload) -> dict:
    """A schema-valid event; keyword arguments override the default payload."""
    return {"ts_ms": ts_ms, "name": name, "payload": {**DEFAULT_PAYLOADS[name], **payload}}
