"""Versioned models, shadow mode, logged predictions and background retraining."""

import json

import joblib
import pytest
from sklearn.dummy import DummyRegressor

from app import model_registry, models, training_jobs
from app.ml_inference import reload_model


@pytest.fixture
def artifacts(tmp_path, monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings, "ML_ARTIFACTS_DIR", tmp_path)
    reload_model()
    yield tmp_path
    reload_model()


def _version(root, version, effort_1_7, source="real"):
    d = root / "models" / version
    d.mkdir(parents=True)
    joblib.dump(DummyRegressor(strategy="constant", constant=effort_1_7).fit([[0]], [effort_1_7]),
                d / "model.joblib")
    (d / "feature_names.json").write_text(json.dumps(["compile_errors"]))
    m = model_registry.read_manifest(root)
    m["versions"][version] = {"data_source": source}
    model_registry.write_manifest(m, root)


def test_no_model_means_heuristic_and_it_is_logged(client, test_db, artifacts):
    client.post("/sessions", json={"session_id": "s"})
    out = client.get("/load/s").json()
    assert out["model_version"] == "heuristic"
    [row] = test_db.query(models.LoadPrediction).all()
    assert (row.context, row.model_version, row.shadow_version) == ("load", "heuristic", None)


def test_shadow_is_logged_not_served_until_promoted(client, admin_client, test_db, artifacts):
    _version(artifacts, "v1", 1.0)  # load 0.0
    _version(artifacts, "v2", 7.0)  # load 1.0
    admin_client.post("/admin/models/v1/promote")
    admin_client.put("/admin/models/shadow", json={"version": "v2"})
    client.post("/sessions", json={"session_id": "s"})
    out = client.get("/load/s").json()
    assert (out["model_version"], out["load_score"], out["label"]) == ("v1", 0.0, "LOW")
    row = test_db.query(models.LoadPrediction).one()
    assert (row.shadow_version, row.shadow_score, row.shadow_label) == ("v2", 1.0, "HIGH")

    # A Paas rating of 9 over that moment: the shadow was right, production wrong.
    test_db.add(models.EffortProbe(session_id="s", ts_ms=row.ts_ms + 1_000, window_ms=60_000, rating_1_9=9,
                                   trigger="timer"))
    test_db.commit()
    cmp = admin_client.get("/admin/models").json()["shadow_comparison"]
    assert cmp["predictions"] == 1 and cmp["label_agreement"] == 0
    assert cmp["mae_vs_ratings"] == {"production": 1.0, "shadow": 0.0}

    state = admin_client.post("/admin/models/v2/promote").json()
    assert state == {"production": "v2", "shadow": None}
    assert client.get("/load/s").json()["model_version"] == "v2"
    assert model_registry.read_manifest()["previous_production"] == "v1"


def test_synthetic_models_cannot_be_promoted(admin_client, artifacts):
    _version(artifacts, "syn", 4.0, source="synthetic")
    r = admin_client.post("/admin/models/syn/promote")
    assert r.status_code == 400 and "synthetic" in r.json()["detail"]
    assert admin_client.post("/admin/models/nope/promote").status_code == 400


def test_legacy_single_file_artifact_is_served(client, artifacts):
    joblib.dump(DummyRegressor(strategy="constant", constant=4.0).fit([[0]], [4.0]), artifacts / "load_model.joblib")
    (artifacts / "feature_names.json").write_text(json.dumps(["compile_errors"]))
    client.post("/sessions", json={"session_id": "s"})
    out = client.get("/load/s").json()
    assert out["model_version"] == "legacy" and out["load_score"] == 0.5


def test_sequencing_estimates_are_logged(client, test_db, artifacts):
    client.post("/sessions", json={"session_id": "s"})
    client.get("/problems/next/s")
    assert test_db.query(models.LoadPrediction).filter_by(context="sequencing").count() == 1


def test_predictions_are_deleted_with_the_participant(student_client, test_db, artifacts):
    student_client.post("/sessions", json={"session_id": "s"})
    student_client.get("/load/s")
    assert student_client.get("/me/data").json()["sessions"][0]["load_predictions"][0]["model_version"]
    student_client.delete("/me/data")
    assert test_db.query(models.LoadPrediction).count() == 0


def _join_jobs():
    for t in list(training_jobs._threads.values()):
        t.join(timeout=10)
    training_jobs._threads.clear()


def test_retrain_runs_in_the_background(admin_client, test_db, artifacts, monkeypatch, tmp_path):
    monkeypatch.setattr(training_jobs, "DATA_PATH", tmp_path / "d.csv")
    monkeypatch.setattr(training_jobs, "SEQUENCES_PATH", tmp_path / "s.npz")
    monkeypatch.setattr(training_jobs, "write_csv", lambda db, p, q: 25)
    monkeypatch.setattr(training_jobs, "run_training", lambda: (0, "...\nMODEL_VERSION=v9\n"))
    r = admin_client.post("/admin/retrain")
    assert r.status_code == 202 and r.json()["status"] in ("queued", "running", "succeeded")
    _join_jobs()
    job = admin_client.get(f"/admin/retrain/jobs/{r.json()['id']}").json()
    assert (job["status"], job["n_samples"], job["model_version"]) == ("succeeded", 25, "v9")
    assert admin_client.get("/admin/retrain/status").json()["job"]["id"] == job["id"]


def test_retrain_needs_enough_labels_and_one_job_at_a_time(admin_client, test_db, artifacts, monkeypatch, tmp_path):
    monkeypatch.setattr(training_jobs, "DATA_PATH", tmp_path / "d.csv")
    monkeypatch.setattr(training_jobs, "SEQUENCES_PATH", tmp_path / "s.npz")
    r = admin_client.post("/admin/retrain")
    _join_jobs()
    job = admin_client.get(f"/admin/retrain/jobs/{r.json()['id']}").json()
    assert job["status"] == "failed" and "Not enough labeled data" in job["message"]

    test_db.add(models.TrainingJob(status="running", created_at_ms=training_jobs.now_ms()))
    test_db.commit()
    assert admin_client.post("/admin/retrain").status_code == 409


def test_stale_running_job_is_marked_failed(test_db):
    test_db.add(models.TrainingJob(status="running", created_at_ms=training_jobs.now_ms() - training_jobs.STALE_MS - 1))
    test_db.commit()
    assert training_jobs.active_job(test_db) is None
    assert test_db.query(models.TrainingJob).one().status == "failed"
