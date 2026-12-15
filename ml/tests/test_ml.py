"""Tests for ml/: metrics, participant-independent splits, the temporal CNN, train.py."""

import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

ML_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ML_DIR)

from evaluation import auc, bootstrap_ci, ece, metrics, splits
from temporal import TemporalCNN


def test_auc_and_ece():
    assert auc(np.array([0.9, 0.8, 0.1]), np.array([1.0, 0.7, 0.0])) == 1.0
    assert auc(np.array([0.2, 0.8]), np.array([1.0, 0.0])) == 0.0
    assert auc(np.array([0.5, 0.5]), np.array([0.5, 0.5])) is None  # midpoint labels only
    assert ece(np.array([0.2, 0.2, 0.8]), np.array([0.2, 0.2, 0.8])) == 0
    assert ece(np.array([0.95, 0.95]), np.array([0.45, 0.45])) == pytest.approx(0.5)
    m = metrics(np.array([1, 7, 4]), np.array([2, 6, 4]))
    assert m["mae"] == pytest.approx(2 / 3) and m["auc"] == 1.0


def test_splits_keep_people_together():
    groups = np.array(["a", "a", "b", "b", "c"])
    scheme, folds = splits(5, groups)
    assert scheme == "leave_one_participant_out" and len(folds) == 3
    for tr, te in folds:
        assert not set(groups[tr]) & set(groups[te])
    scheme, _ = splits(5, None)
    assert "NOT participant-independent" in scheme


def test_bootstrap_resamples_people():
    y = np.array([1, 2, 6, 7] * 5, dtype=float)
    ci = bootstrap_ci(y, y + 0.5, np.repeat(list("abcde"), 4), n_boot=200)
    assert ci["mae"] == [0.5, 0.5]


def test_temporal_cnn_gradients_match_finite_differences():
    rng = np.random.default_rng(0)
    m = TemporalCNN(channels=4, kernel=3, weight_decay=0.01)
    m._init(5)
    Xp = m._patches(rng.normal(size=(6, 8, 5)))
    t = rng.normal(size=6)
    _, g = m._loss_grads(Xp, t, m.params)
    eps = 1e-6
    for k, p in m.params.items():
        for i in [(0,) * p.ndim, tuple(s - 1 for s in p.shape)]:
            plus = {kk: vv.copy() for kk, vv in m.params.items()}
            minus = {kk: vv.copy() for kk, vv in m.params.items()}
            plus[k][i] += eps
            minus[k][i] -= eps
            num = (m._loss_grads(Xp, t, plus)[0] - m._loss_grads(Xp, t, minus)[0]) / (2 * eps)
            assert g[k][i] == pytest.approx(num, rel=1e-4, abs=1e-7), (k, i)


def test_temporal_cnn_learns_a_late_burst():
    """Effort depends on what happened in the last steps, not on the total."""
    rng = np.random.default_rng(1)
    X = rng.normal(0, 0.3, size=(200, 18, 3))
    late = rng.integers(0, 2, 200)
    X[late == 1, -3:, 0] += 2.0
    X[late == 0, :3, 0] += 2.0  # same total, but early
    y = 2 + 4 * late
    model = TemporalCNN(epochs=200).fit(X[:150], y[:150])
    assert np.mean(np.abs(model.predict(X[150:]) - y[150:])) < 0.5


def _rows(source=None):
    rng = np.random.default_rng(2)
    rows = []
    for p in range(5):
        for _ in range(12):
            e = rng.uniform(1, 7)
            rows.append({"participant": f"p{p}", "session_id": f"s{p}", "ts_ms": len(rows), "window_ms": 120000,
                         "source": source or "paas_1_9", "compile_errors": e + rng.normal(0, 0.5),
                         "z_compile_errors_60s": e / 2, "blink_rate": rng.normal(15, 2),
                         "baseline_ready": 1, "effort": (e - 1) / 6, "effort_label": e})
    return rows


def _train(tmp_path, rows, *args):
    pd.DataFrame(rows).to_csv(tmp_path / "d.csv", index=False)
    env = {**os.environ, "TRAINING_DATA_PATH": str(tmp_path / "d.csv"), "ML_ARTIFACTS_DIR": str(tmp_path),
           "TRAINING_SEQUENCES_PATH": str(tmp_path / "none.npz")}
    return subprocess.run([sys.executable, os.path.join(ML_DIR, "train.py"), *args], env=env,
                          capture_output=True, text=True, check=False)


def test_train_script_end_to_end(tmp_path):
    out = _train(tmp_path, _rows())
    assert out.returncode == 0, out.stderr
    version = out.stdout.strip().splitlines()[-1].removeprefix("MODEL_VERSION=")
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["shadow"] == version and manifest["production"] is None  # shadow until promoted
    meta = manifest["versions"][version]
    assert meta["data_source"] == "real" and meta["reportable"] is True
    vdir = tmp_path / "models" / version
    report = json.loads((vdir / "evaluation_report.json").read_text())
    assert report["evaluation"] == "leave_one_participant_out" and report["n_participants"] == 5
    assert set(report["ablation"]) == {"all", "telemetry_only", "raw_10s"}
    assert report["ablation"]["telemetry_only"]["n_features"] == 3  # blink_rate dropped
    assert report["results"][report["best_model"]]["auc"] > 0.8
    assert json.loads((vdir / "feature_names.json").read_text()) == [
        "compile_errors", "z_compile_errors_60s", "blink_rate", "baseline_ready"]
    assert (vdir / "model.joblib").exists()

    out = _train(tmp_path, _rows(), "--promote")
    v2 = out.stdout.strip().splitlines()[-1].removeprefix("MODEL_VERSION=")
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert v2 != version and manifest["production"] == v2 and manifest["shadow"] == version


def test_synthetic_data_is_never_reportable(tmp_path):
    out = _train(tmp_path, _rows("synthetic"))
    assert out.returncode == 0, out.stderr
    assert "SYNTHETIC DATA" in out.stdout
    meta = next(iter(json.loads((tmp_path / "manifest.json").read_text())["versions"].values()))
    assert meta["data_source"] == "synthetic" and meta["reportable"] is False
    mixed = _rows("synthetic")[:30] + _rows()[30:]
    out = _train(tmp_path, mixed)
    assert out.returncode == 2 and "mixes synthetic and real" in out.stdout


# --- open-science reproduction (ml/reproduce.py) ---------------------------

def test_reproduce_demo_is_deterministic_and_flags_synthetic(tmp_path):
    import reproduce

    a = reproduce.main(["--demo", "--n-boot", "20"])
    b = reproduce.main(["--demo", "--n-boot", "20", "--out", str(tmp_path / "r.json")])
    assert a["summary"]["source"] == "synthetic" and a["summary"]["participants"] == 12
    assert a["scheme"] == "leave_one_participant_out"
    assert [r["mae"] for r in a["models"]] == [r["mae"] for r in b["models"]]
    assert {r["model"].split(" / ")[1] for r in a["ablation"]} >= {"all", "telemetry_only"}
    assert json.loads((tmp_path / "r.json").read_text())["best"] == a["best"]


def test_reproduce_refuses_a_modified_release(tmp_path):
    import reproduce

    rel = reproduce.demo_release(tmp_path / "rel")
    with open(rel / "windows.csv", "a") as f:
        f.write("tampered\n")
    with pytest.raises(ValueError, match="checksum"):
        reproduce.load_release(rel)


def test_notebook_matches_script():
    r = subprocess.run([sys.executable, os.path.join(ML_DIR, "make_notebook.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
