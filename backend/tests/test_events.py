from tests.events import ev


def test_batch_ingestion_returns_correct_count(client, sample_session_id):
    # Create session first
    client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": False,
    })

    events = [
        ev("compile_error", 1000),
        ev("run_code", 2000),
        ev("correct_answer", 3000),
    ]
    resp = client.post("/events/batch", json={
        "session_id": sample_session_id,
        "events": events,
    })
    assert resp.status_code == 200
    assert resp.json()["ingested"] == 3


def test_empty_batch_returns_zero(client, sample_session_id):
    # Create session first
    client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": False,
    })

    resp = client.post("/events/batch", json={
        "session_id": sample_session_id,
        "events": [],
    })
    assert resp.status_code == 200
    assert resp.json()["ingested"] == 0
