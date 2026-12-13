"""Server-side timestamps and clock-skew correction."""

from app import models
from app.timestamps import MAX_AGE_MS, ClockCorrection

HOUR = 3_600_000


def test_correction_applies_batch_offset():
    c = ClockCorrection.for_batch(sent_at_ms=1_000, received_at_ms=1_000 + HOUR)
    assert c.offset_ms == HOUR
    assert c.correct(500) == 500 + HOUR


def test_future_events_are_clamped_to_receive_time():
    c = ClockCorrection.for_batch(sent_at_ms=None, received_at_ms=10_000)
    assert c.correct(99_999_999) == 10_000


def test_ancient_events_are_dropped():
    now = 10 * MAX_AGE_MS
    c = ClockCorrection.for_batch(sent_at_ms=now, received_at_ms=now)
    assert c.correct(now - MAX_AGE_MS - 1) is None
    assert c.correct(now - MAX_AGE_MS + 1) is not None


def _session(client, sid="ts-session"):
    client.post("/sessions", json={"session_id": sid, "consent_telemetry": True, "consent_webcam": True})
    return sid


def test_skewed_client_events_are_stored_in_server_time(client, test_db, clock):
    clock.ms = 1_000_000_000_000  # server: ~2001
    sid = _session(client)
    skew = 2 * HOUR  # client clock runs two hours fast
    client_now = clock.ms + skew
    resp = client.post("/events/batch", json={
        "session_id": sid,
        "sent_at_ms": client_now,
        "events": [{"ts_ms": client_now - 3_000, "name": "run_code"}],
    })
    assert resp.status_code == 200
    assert resp.json()["clock_offset_ms"] == -skew
    ev = test_db.query(models.Event).filter_by(session_id=sid).one()
    assert ev.ts_ms == clock.ms - 3_000
    assert ev.client_ts_ms == client_now - 3_000
    assert ev.received_at_ms == clock.ms


def test_skewed_events_still_land_in_the_load_window(client, clock):
    clock.ms = 1_000_000_000_000
    sid = _session(client)
    client_now = clock.ms - 5 * HOUR  # client clock five hours slow
    client.post("/events/batch", json={
        "session_id": sid,
        "sent_at_ms": client_now,
        "events": [{"ts_ms": client_now - 1_000, "name": "compile_error"} for _ in range(4)],
    })
    # No end_ts_ms: the window ends at server "now" and still sees the events.
    data = client.get(f"/load/{sid}").json()
    assert data["load_score"] > 0


def test_labels_and_webcam_are_corrected(client, test_db, clock):
    clock.ms = 1_000_000_000_000
    sid = _session(client)
    client_now = clock.ms + HOUR
    label = {"session_id": sid, "ts_ms": client_now, "rating_1_7": 5, "sent_at_ms": client_now}
    client.post("/labels/effort", json=label)
    cam = {"session_id": sid, "sent_at_ms": client_now, "features": [{"ts_ms": client_now}]}
    client.post("/webcam/batch", json=cam)
    assert test_db.query(models.EffortLabel).one().ts_ms == clock.ms
    assert test_db.query(models.WebcamFeature).one().ts_ms == clock.ms


def test_old_label_rejected(client, clock):
    clock.ms = 10 * MAX_AGE_MS
    sid = _session(client)
    r = client.post("/labels/effort", json={"session_id": sid, "ts_ms": 1, "rating_1_7": 5, "sent_at_ms": clock.ms})
    assert r.status_code == 400


def test_old_events_dropped_and_counted(client, clock):
    clock.ms = 10 * MAX_AGE_MS
    sid = _session(client)
    r = client.post("/events/batch", json={
        "session_id": sid,
        "sent_at_ms": clock.ms,
        "events": [{"ts_ms": 1, "name": "x"}, {"ts_ms": clock.ms - 100, "name": "y"}],
    })
    assert r.json()["ingested"] == 1 and r.json()["dropped"] == 1


def test_batch_size_is_capped(client):
    sid = _session(client)
    r = client.post("/events/batch", json={"session_id": sid, "events": [{"ts_ms": 1, "name": "x"}] * 501})
    assert r.status_code == 422
