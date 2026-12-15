"""On-device privacy mode (app/on_device.py, app/portable_model.py)."""

import json
import math
import subprocess
import sys
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor

from app import model_registry, models, on_device, portable_model
from app.features import heuristic_load_score
from app.load_features import FEATURE_COLUMNS, LoadFeatures, load_baseline
from app.ml_inference import reload_model
from tests.events import ev

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND.parent / "frontend" / "src" / "__tests__" / "fixtures" / "on_device.json"
NAMES = [f"x{i}" for i in range(6)]


def _data(seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(300, 6))
    X[:, 4] = 0.0  # a constant column: scaler scale 1, never split on
    y = 2 * X[:, 0] + np.sin(3 * X[:, 1]) + (X[:, 2] > 0.5) + rng.normal(0, 0.1, 300)
    return X, y, rng.normal(size=(200, 6))


@pytest.mark.parametrize("model", [
    GradientBoostingRegressor(n_estimators=40, max_depth=3, random_state=0),
    GradientBoostingRegressor(n_estimators=10, init="zero", random_state=0),
    RandomForestRegressor(n_estimators=15, max_depth=6, random_state=0),
    DecisionTreeRegressor(max_depth=4, random_state=0),
    make_pipeline(StandardScaler(), Ridge(alpha=2.0)),
    Ridge(alpha=0.5),
    LinearRegression(),
], ids=lambda m: type(m).__name__)
def test_exported_models_predict_exactly_like_scikit_learn(model):
    X, y, Xt = _data()
    model.fit(X, y)
    doc = json.loads(json.dumps(portable_model.export(model, NAMES)))  # survives JSON
    got = np.array([portable_model.predict(doc, dict(zip(NAMES, row, strict=True))) for row in Xt])
    np.testing.assert_allclose(got, model.predict(Xt), rtol=0, atol=1e-9)


def test_unsupported_models_are_refused():
    X, y, _ = _data()
    with pytest.raises(portable_model.Unsupported):
        portable_model.export(KNeighborsRegressor().fit(X, y), NAMES)
    with pytest.raises(portable_model.Unsupported):
        portable_model.export(Ridge().fit(X, y), NAMES[:3])
    with pytest.raises(portable_model.Unsupported):
        portable_model.export(GradientBoostingRegressor(loss="absolute_error", n_estimators=3).fit(X, y), NAMES)


# --- the browser fixture ------------------------------------------------------------------


def test_the_browser_fixture_is_up_to_date():
    r = subprocess.run([sys.executable, "scripts/make_on_device_fixture.py", "--check"], cwd=BACKEND,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_the_fixture_matches_the_server_code():
    fx = json.loads(FIXTURE.read_text())
    assert fx["webcam_columns"] == on_device.WEBCAM_COLUMNS
    assert fx["feature_columns"] == FEATURE_COLUMNS
    assert set(on_device.WEBCAM_COLUMNS) <= set(FEATURE_COLUMNS)
    for case in fx["webcam"]:
        assert on_device.webcam_columns(case["rows"], case["baseline"], case["t"]) == case["expected"]
    for case in fx["models"]:
        for x, want in zip(case["inputs"], case["expected"], strict=True):
            assert portable_model.predict(case["model"], x) == want
    for case in fx["heuristic"]:
        score, conf, label, action = heuristic_load_score(case["features"])
        assert {"score": score, "confidence": conf, "label": label, "action": action} == case["expected"]
    # Some cases exercise z-scores (a baseline of 6+ windows), some don't.
    readies = [any(v for k, v in c["expected"].items() if k.startswith("z_")) for c in fx["webcam"]]
    assert any(readies) and not all(readies)


def test_on_device_columns_equal_what_the_server_computes_from_the_same_rows(student_client, test_db):
    """The webcam columns built on the device equal the server's own, given the same baseline."""
    student_client.post("/sessions", json={"session_id": "s", "consent_webcam": True})
    uid = student_client.user.id
    rng = np.random.default_rng(3)
    rows = []
    for i in range(240):
        ts = 1_000_000 + i * 1500
        test_db.add(models.Event(session_id="s", ts_ms=ts, name="run_code", payload={}))
        row = {"ts_ms": ts + 300, "face_present": float(rng.choice([0, 1, 1])),
               "gaze_on_screen": float(rng.uniform()), "gaze_dispersion": float(rng.uniform(0, .3)),
               "blink_rate": float(rng.uniform(5, 25)), "head_motion": float(rng.uniform()),
               "away_events": int(rng.choice([0, 0, 1])), "calibrated": bool(rng.choice([True, False]))}
        rows.append(row)
        test_db.add(models.WebcamFeature(session_id="s", **row))
    test_db.commit()
    baseline = load_baseline(test_db, uid, "s")
    assert len(baseline.samples) >= 6
    for t in (1_000_000 + 30_000, 1_000_000 + 60_000, 1_000_000 + 200_000, 1_000_000 + 350_000):
        # Like the server, the device only has the baseline windows it saw up to now.
        device_baseline = [on_device.webcam_window(rows, ts, 10_000) for ts, _ in baseline.samples if ts <= t]
        server = LoadFeatures(test_db).at("s", uid, t)
        device = on_device.webcam_columns(rows, device_baseline, t)
        for c in on_device.WEBCAM_COLUMNS:
            assert device[c] == pytest.approx(server[c], abs=1e-9), c


# --- sessions and the API -------------------------------------------------------------------


def test_an_on_device_session_never_accepts_webcam_uploads(student_client, test_db):
    r = student_client.post("/sessions", json={"session_id": "s", "consent_webcam": True, "webcam_on_device": True})
    assert r.json()["consent_webcam"] is False and r.json()["webcam_on_device"] is True
    sess = test_db.get(models.Session, "s")
    assert sess.webcam_on_device and not sess.consent_webcam
    r = student_client.post("/webcam/batch", json={"session_id": "s", "sent_at_ms": 0, "features": [
        {"ts_ms": 1, "face_present": 1, "gaze_on_screen": 1, "gaze_dispersion": 0, "blink_rate": 10,
         "head_motion": 0, "away_events": 0}]})
    assert r.status_code == 403
    assert test_db.query(models.WebcamFeature).count() == 0


def test_load_can_return_the_features_it_used(student_client):
    student_client.post("/sessions", json={"session_id": "s", "webcam_on_device": True})
    student_client.post("/events/batch", json={"session_id": "s", "schema_version": 3, "sent_at_ms": 10_000,
                                               "events": [ev("compile_error", 9_000)]})
    plain = student_client.get("/load/s").json()
    assert plain["features"] is None
    out = student_client.get("/load/s", params={"include_features": "true"}).json()
    assert set(out["features"]) == set(FEATURE_COLUMNS)
    assert out["features"]["compile_errors"] == 1
    assert all(out["features"][c] == 0 for c in on_device.WEBCAM_COLUMNS)


@pytest.fixture
def artifacts(tmp_path, monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings, "ML_ARTIFACTS_DIR", tmp_path)
    monkeypatch.setattr(on_device, "_exported", {})
    reload_model()
    yield tmp_path
    reload_model()


def _install(root, version, model, names):
    d = root / "models" / version
    d.mkdir(parents=True)
    joblib.dump(model, d / "model.joblib")
    (d / "feature_names.json").write_text(json.dumps(names))
    m = model_registry.read_manifest(root)
    m["versions"][version] = {"data_source": "real"}
    m["production"] = version
    model_registry.write_manifest(m, root)


def test_the_model_endpoint_serves_the_production_model_as_json(student_client, artifacts):
    out = student_client.get("/on-device/model").json()
    assert out["version"] == "heuristic" and out["model"] is None
    assert out["webcam_columns"] == on_device.WEBCAM_COLUMNS

    X, y, Xt = _data()
    names = ["compile_errors", "wrong", "pause_mean_ms", "face_present", "blink_rate", "z_head_motion_60s"]
    m = GradientBoostingRegressor(n_estimators=10, max_depth=2, random_state=0).fit(X, y)
    _install(artifacts, "v1", m, names)
    out = student_client.get("/on-device/model").json()
    assert out["version"] == "v1" and out["model"]["feature_names"] == names
    x = dict(zip(names, Xt[0], strict=True))
    assert portable_model.predict(out["model"], x) == pytest.approx(m.predict(Xt[:1])[0], abs=1e-9)


def test_a_model_that_cannot_run_on_the_device_falls_back_to_the_heuristic(student_client, artifacts):
    X, y, _ = _data()
    _install(artifacts, "knn", KNeighborsRegressor().fit(X, y), NAMES)
    assert student_client.get("/on-device/model").json() == {
        "version": "heuristic", "model": None, "webcam_columns": on_device.WEBCAM_COLUMNS}


def test_the_model_needs_a_login(anon_client):
    assert anon_client.get("/on-device/model").status_code == 401


# --- federated calibration ---------------------------------------------------------------


def test_calibration_is_published_only_from_enough_learners(make_client, test_db):
    learners = [make_client("student") for _ in range(on_device.K_MIN)]
    for i, c in enumerate(learners[:-1]):
        assert c.post("/on-device/calibration", json={
            "model_version": "v1", "d_slope": 0.1 * i, "d_intercept": -0.02}).status_code == 200
    first = learners[0].get("/on-device/calibration", params={"model_version": "v1"}).json()
    assert first == {"slope": 1.0, "intercept": 0.0, "contributors": 0, "model_version": "v1"}
    learners[-1].post("/on-device/calibration", json={"model_version": "v1", "d_slope": 0.4, "d_intercept": -0.02})
    out = learners[0].get("/on-device/calibration", params={"model_version": "v1"}).json()
    assert out["contributors"] == on_device.K_MIN
    assert out["slope"] == pytest.approx(1 + (0 + .1 + .2 + .3 + .4) / 5)
    assert out["intercept"] == pytest.approx(-0.02)
    # Other model versions have their own calibration.
    other = learners[0].get("/on-device/calibration", params={"model_version": "v2"}).json()
    assert other["contributors"] == 0


def test_one_update_per_learner_and_model_and_updates_are_clipped(student_client, test_db):
    for d in (0.2, 3.0):
        student_client.post("/on-device/calibration", json={"model_version": "v1", "d_slope": d, "d_intercept": 4.0})
    [row] = test_db.query(models.CalibrationUpdate).all()
    assert math.hypot(row.d_slope, row.d_intercept) == pytest.approx(on_device.CLIP)
    assert row.d_slope / row.d_intercept == pytest.approx(3.0 / 4.0)


def test_non_finite_updates_are_refused(test_db, student_client):
    with pytest.raises(ValueError):
        on_device.record_update(test_db, student_client.user.id, "v1", float("nan"), 0.0)


def test_calibration_updates_are_exported_and_deleted_with_the_account(student_client, test_db):
    student_client.post("/on-device/calibration", json={"model_version": "v1", "d_slope": 0.1, "d_intercept": 0.0})
    exported = student_client.get("/me/data").json()
    assert [u["model_version"] for u in exported["calibration_updates"]] == ["v1"]
    assert student_client.request("DELETE", "/me/data", params={"include_account": "true"}).status_code == 200
    assert test_db.query(models.CalibrationUpdate).count() == 0
