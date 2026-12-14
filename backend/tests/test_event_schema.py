import pytest

from app import event_schema, models
from app.event_schema import EventRejected, validate_event
from app.features import compute_features
from tests.events import DEFAULT_PAYLOADS, ev


def _session(c, sid="schema-s"):
    assert c.post("/sessions", json={"session_id": sid, "consent_telemetry": True}).status_code == 200
    return sid


def _post(c, sid, events, version=2):
    return c.post("/events/batch", json={"session_id": sid, "schema_version": version, "events": events})


@pytest.mark.parametrize("name", sorted(event_schema.EVENTS))
def test_every_event_has_a_valid_example(name):
    assert name in DEFAULT_PAYLOADS
    validate_event(name, DEFAULT_PAYLOADS[name], event_schema.EVENT_SCHEMA_VERSION)


@pytest.mark.parametrize("name, payload, reason", [
    ("nope", {}, "unknown event"),
    ("run_code", {"problem_id": "sum_two", "code_len": 4, "mode": "local", "code": "x=1"}, "code"),
    ("run_code", {"problem_id": "sum_two", "code_len": -1, "mode": "local"}, "code_len"),
    ("run_code", {"problem_id": "sum_two", "code_len": 1, "mode": "debug"}, "mode"),
    ("run_code", {"problem_id": "Robert'); DROP", "code_len": 1, "mode": "local"}, "problem_id"),
    ("compile_error", {"problem_id": "sum_two", "mode": "local", "error_type": "Unexpected token 'x'"}, "error_type"),
    ("effort_rating", {"rating_1_7": 9}, "rating_1_7"),
    ("visibility_change", {"state": "minimised"}, "state"),
    ("idle", {"duration_ms": -5}, "duration_ms"),
])
def test_invalid_events_are_rejected(name, payload, reason):
    with pytest.raises(EventRejected, match=reason):
        validate_event(name, payload, 2)


def test_v1_drops_unknown_keys_and_new_events():
    out = validate_event("run_code", {"problem_id": "sum_two", "code_len": 3, "mode": "local", "extra": 1}, 1)
    assert "extra" not in out
    with pytest.raises(EventRejected, match="unknown event"):
        validate_event("idle", {"duration_ms": 1}, 1)


def test_unsupported_version_is_refused(client):
    sid = _session(client)
    assert _post(client, sid, [ev("run_code", 5_000)], version=99).status_code == 422


def test_bad_events_are_dropped_individually(client, test_db):
    sid = _session(client)
    events = [
        ev("run_code", 5_000, changed_since_last_run=False),
        {"ts_ms": 5_000, "name": "run_code", "payload": {"source": "secret"}},
        ev("idle", 6_000),
    ]
    r = _post(client, sid, events)
    body = r.json()
    assert r.status_code == 200
    assert body["ingested"] == 2 and body["dropped"] == 1
    assert body["rejected"][0]["index"] == 1
    rows = test_db.query(models.Event).filter_by(session_id=sid).order_by(models.Event.id).all()
    assert [(e.name, e.schema_version) for e in rows] == [("run_code", 2), ("idle", 2)]
    # Normalized: defaults filled in, nothing beyond the schema stored.
    assert rows[1].payload == {"duration_ms": 45_000}


def test_legacy_batches_without_version_still_work(client, test_db):
    sid = _session(client)
    r = client.post("/events/batch", json={"session_id": sid, "events": [ev("run_code", 5_000)]})
    assert r.json()["ingested"] == 1
    assert test_db.query(models.Event).filter_by(session_id=sid).one().schema_version == 1


def test_schema_endpoint_is_public(anon_client):
    body = anon_client.get("/events/schema").json()
    assert body["version"] == event_schema.EVENT_SCHEMA_VERSION
    assert "keystroke_batch" in body["events"]
    assert body["events"]["run_code"]["additionalProperties"] is False


class _E:
    def __init__(self, name, payload):
        self.name, self.payload = name, payload


def test_v2_signals_reach_the_feature_vector():
    events = [
        _E("keystroke_batch", {"chars_typed": 5, "deletes": 0, "iki_count": 4, "iki_median_ms": 180, "long_pauses": 1}),
        _E("keystroke_batch", {"chars_typed": 5, "deletes": 0, "iki_count": 4, "iki_median_ms": 220, "long_pauses": 2}),
        _E("idle", {"duration_ms": 40_000}),
        _E("visibility_change", {"state": "hidden"}),
        _E("visibility_change", {"state": "visible", "hidden_ms": 12_000}),
        _E("run_code", {"changed_since_last_run": False}),
        _E("run_code", {"changed_since_last_run": True}),
        _E("run_code", {}),
    ]
    f = compute_features(events, [])
    assert f["iki_median_ms"] == 200
    assert f["long_pauses"] == 3
    assert f["idle_ms"] == 40_000
    assert f["tab_switches"] == 1 and f["tab_hidden_ms"] == 12_000
    assert f["runs_without_change"] == 1
    assert f["run_code"] == 3


def test_v3_events_need_v3():
    validate_event("edit_progress", DEFAULT_PAYLOADS["edit_progress"], 3)
    for v in (1, 2):
        with pytest.raises(EventRejected, match="unknown event"):
            validate_event("problem_reread", DEFAULT_PAYLOADS["problem_reread"], v)
    # v2 still accepts its own events.
    validate_event("idle", {"duration_ms": 1}, 2)


def test_edit_trajectory_and_rereads_reach_features():
    events = [
        _E("edit_progress", {"problem_id": "a", "edit_distance_from_last": 10, "edit_distance_from_start": 10}),
        _E("edit_progress", {"problem_id": "a", "edit_distance_from_last": 5, "edit_distance_from_start": 15}),
        _E("edit_progress", {"problem_id": "a", "edit_distance_from_last": 12, "edit_distance_from_start": 3}),
        _E("edit_progress", {"problem_id": "b", "edit_distance_from_last": 4, "edit_distance_from_start": 4}),
        _E("problem_reread", {"via": "pointer", "dwell_ms": 1500}),
        _E("problem_reread", {"via": "scroll"}),
    ]
    f = compute_features(events, [])
    assert f["edit_churn"] == 31
    assert f["edit_reverts"] == 1
    assert f["rereads"] == 2 and f["reread_ms"] == 1500
