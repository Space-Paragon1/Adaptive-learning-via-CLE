def test_webcam_batch_ingestion(client, sample_session_id):
    # Create session first
    client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": True,
    })

    features = [
        {
            "ts_ms": 1000,
            "face_present": 1.0,
            "gaze_on_screen": 0.9,
            "gaze_dispersion": 0.1,
            "blink_rate": 15.0,
            "head_motion": 0.2,
            "away_events": 0,
        },
        {
            "ts_ms": 2000,
            "face_present": 0.8,
            "gaze_on_screen": 0.7,
            "gaze_dispersion": 0.3,
            "blink_rate": 18.0,
            "head_motion": 0.5,
            "away_events": 1,
        },
    ]
    resp = client.post("/webcam/batch", json={
        "session_id": sample_session_id,
        "features": features,
    })
    assert resp.status_code == 200
    assert resp.json()["ingested"] == 2


def _cam_session(client, sid="cam-q"):
    client.post("/sessions", json={"session_id": sid, "consent_telemetry": True, "consent_webcam": True})
    return sid


def test_webcam_quality_fields_are_stored(client, test_db):
    from app import models

    sid = _cam_session(client)
    f = {"ts_ms": 5_000, "face_present": 1.0, "blink_rate": 14.0, "frames": 30, "fps": 15.0, "calibrated": True}
    assert client.post("/webcam/batch", json={"session_id": sid, "features": [f]}).json()["ingested"] == 1
    row = test_db.query(models.WebcamFeature).filter_by(session_id=sid).one()
    assert (row.frames, row.fps, row.calibrated) == (30, 15.0, True)


def test_webcam_values_out_of_range_or_unknown_are_refused(client):
    sid = _cam_session(client)
    for bad in ({"ts_ms": 5_000, "face_present": 1.5}, {"ts_ms": 5_000, "image": "data:..."}):
        r = client.post("/webcam/batch", json={"session_id": sid, "features": [bad]})
        assert r.status_code == 422


def test_uncalibrated_windows_dont_dilute_blink_rate():
    from app.features import compute_features

    class W:
        def __init__(self, blink_rate, calibrated):
            self.blink_rate, self.calibrated = blink_rate, calibrated
            self.face_present = self.gaze_on_screen = self.gaze_dispersion = self.head_motion = 0.0
            self.away_events = 0

    f = compute_features([], [W(0.0, False), W(16.0, True), W(12.0, None)])
    assert f["blink_rate"] == 14.0
