import pytest


def test_effort_label_ingestion(client, sample_session_id):
    # Create session first
    client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": False,
    })

    resp = client.post("/labels/effort", json={
        "session_id": sample_session_id,
        "ts_ms": 5000,
        "rating_1_7": 4,
    })
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_rating_zero_returns_400(client, sample_session_id):
    # Create session first
    client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": False,
    })

    resp = client.post("/labels/effort", json={
        "session_id": sample_session_id,
        "ts_ms": 5000,
        "rating_1_7": 0,
    })
    assert resp.status_code == 400


def test_rating_eight_returns_400(client, sample_session_id):
    # Create session first
    client.post("/sessions", json={
        "session_id": sample_session_id,
        "consent_telemetry": True,
        "consent_webcam": False,
    })

    resp = client.post("/labels/effort", json={
        "session_id": sample_session_id,
        "ts_ms": 5000,
        "rating_1_7": 8,
    })
    assert resp.status_code == 400


# --- experience sampling (Paas 1-9) ----------------------------------------

def _probe(**over):
    body = {"session_id": "probe-s", "prompted_at_ms": 9_000, "rating_1_9": 7, "trigger": "timer",
            "window_ms": 180_000, "problem_id": "sum_two", "response_ms": 2_400, "sent_at_ms": 10_000}
    return {**body, **over}


def test_paas_probe_is_stored_with_its_window(student_client, test_db):
    from app import models
    student_client.post("/sessions", json={"session_id": "probe-s"})
    assert student_client.post("/labels/paas", json=_probe()).status_code == 200
    assert student_client.post("/labels/paas", json=_probe(rating_1_9=None, trigger="after_problem")).status_code == 200
    rows = test_db.query(models.EffortProbe).order_by(models.EffortProbe.id).all()
    got = [(r.rating_1_9, r.trigger, r.window_ms) for r in rows]
    assert got == [(7, "timer", 180_000), (None, "after_problem", 180_000)]
    # Server time of the prompt, not of the answer.
    assert rows[0].ts_ms == 9_000 and rows[0].client_ts_ms == 9_000


@pytest.mark.parametrize("bad", [
    {"rating_1_9": 0}, {"rating_1_9": 10}, {"trigger": "random"}, {"window_ms": 5_000},
    {"window_ms": 3_600_000}, {"comment": "hi"},
])
def test_invalid_probes_are_refused(student_client, bad):
    student_client.post("/sessions", json={"session_id": "probe-s"})
    assert student_client.post("/labels/paas", json=_probe(**bad)).status_code == 422


def test_probes_need_session_ownership(student_client, make_client):
    student_client.post("/sessions", json={"session_id": "probe-s"})
    assert make_client("student").post("/labels/paas", json=_probe()).status_code == 404


def test_paas_and_slider_labels_pool_on_one_scale(client, test_db):
    from app import labels
    client.post("/sessions", json={"session_id": "probe-s"})
    client.post("/labels/effort", json={"session_id": "probe-s", "ts_ms": 9_500, "rating_1_7": 7})
    client.post("/labels/paas", json=_probe(rating_1_9=1))
    client.post("/labels/paas", json=_probe(rating_1_9=None))  # a skip is not a label
    got = labels.all_labels(test_db)
    pooled = [(lb.source, lb.effort, lb.window_ms) for lb in got]
    assert pooled == [("paas_1_9", 0.0, 180_000), ("slider_1_7", 1.0, 10_000)]
    assert client.get("/analytics/aggregate").json()["mean_load_score"] == 0.5
    assert client.get("/analytics/sessions").json()[0]["mean_load"] == 0.5


def test_label_feature_window_matches_what_it_covers(client, test_db):
    """A probe covering 3 minutes sees errors from 2 minutes before the prompt."""
    from app import models
    from app.routers.admin_router import _export_training_data
    client.post("/sessions", json={"session_id": "probe-s"})
    test_db.add(models.Event(session_id="probe-s", ts_ms=200_000 - 120_000, name="compile_error",
                             payload={"problem_id": "sum_two", "mode": "local"}))
    test_db.commit()
    client.post("/labels/paas", json=_probe(prompted_at_ms=200_000, sent_at_ms=200_000))
    corr_n = client.get("/analytics/feature_correlations").json()["sample_size"]
    assert corr_n == 1
    from app.features import SessionWindows
    w = SessionWindows(test_db, "probe-s")
    assert w.features(200_000, 180_000)["compile_errors"] == 1
    assert w.features(200_000)["compile_errors"] == 0  # the old 10 s window would miss it
    assert _export_training_data is not None


def test_probes_are_exported_and_deleted(student_client, test_db):
    from app import models
    student_client.post("/sessions", json={"session_id": "probe-s"})
    student_client.post("/labels/paas", json=_probe())
    data = student_client.get("/me/data").json()
    assert data["sessions"][0]["effort_probes"][0]["rating_1_9"] == 7
    student_client.delete("/me/data")
    assert test_db.query(models.EffortProbe).count() == 0
