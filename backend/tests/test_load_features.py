"""Multi-scale features with a per-person baseline (app/load_features.py)."""

import pytest

from app import models
from app.features import SessionWindows, heuristic_load_score
from app.load_features import (
    BASELINE_SAMPLES,
    FEATURE_COLUMNS,
    MIN_BASELINE,
    Z_CLIP,
    LoadFeatures,
    active_times,
)


def _user(db, name):
    u = models.User(email=f"{name}@x.org", display_name=name, password_hash="x")
    db.add(u)
    db.flush()
    return u.id


def _typing(db, sid, start, seconds, pause_ms, step_ms=2_000):
    """A learner typing steadily: a keystroke batch every 2 s."""
    for k in range(seconds * 1000 // step_ms):
        db.add(models.Event(session_id=sid, ts_ms=start + k * step_ms, name="keystroke_batch",
                            payload={"pause_mean_ms": pause_ms, "chars_typed": 10, "deletes": 1}))


def test_active_times_skip_gaps_and_stop_at_limit():
    ts = [0, 4_000, 9_000, 500_000, 505_000]
    assert active_times(ts) == [0, 10_000, 500_000]  # nothing in (10 s, 20 s]: jump to the next event
    ts = [k * 2_000 for k in range(100)]
    assert active_times(ts, limit=3) == [0, 10_000, 20_000]


def test_longer_windows_see_older_events(test_db):
    test_db.add(models.Session(id="s"))
    test_db.add(models.Event(session_id="s", ts_ms=100_000 - 40_000, name="compile_error", payload={}))
    test_db.add(models.Event(session_id="s", ts_ms=100_000 - 120_000 + 1, name="wrong_answer", payload={}))
    test_db.commit()
    f = LoadFeatures(test_db).at("s", None, 100_000)
    assert set(f) == set(FEATURE_COLUMNS)
    assert (f["compile_errors"], f["compile_errors_60s"], f["compile_errors_180s"]) == (0, 1, 1)
    assert (f["wrong"], f["wrong_60s"], f["wrong_180s"]) == (0, 0, 1)


def test_baseline_needs_a_minute_and_never_looks_ahead(test_db):
    test_db.add(models.Session(id="s"))
    _typing(test_db, "s", 0, 600, pause_ms=800)
    test_db.commit()
    lf = LoadFeatures(test_db)
    w = SessionWindows(test_db, "s")
    early = lf.from_windows(w, None, (MIN_BASELINE - 2) * 10_000)
    assert early["baseline_ready"] == 0 and early["z_pause_mean_ms"] == 0
    later = lf.from_windows(w, None, 300_000)
    assert later["baseline_ready"] == 1
    base = lf.baseline(None, "s")
    assert len(base.samples) == BASELINE_SAMPLES
    assert base.stats((MIN_BASELINE - 2) * 10_000) is None  # only samples up to t


def test_zscores_compare_each_person_with_themselves(test_db):
    """A fast and a slow typer at their usual pace both score about 0; raw pauses differ 5x."""
    fast, slow = _user(test_db, "fast"), _user(test_db, "slow")
    test_db.add_all([models.Session(id="f", user_id=fast), models.Session(id="sl", user_id=slow)])
    for sid, pause in (("f", 300), ("sl", 1500)):
        _typing(test_db, sid, 0, 600, pause)
    test_db.commit()
    lf = LoadFeatures(test_db)
    f, s = lf.at("f", fast, 400_000), lf.at("sl", slow, 400_000)
    assert (f["pause_mean_ms"], s["pause_mean_ms"]) == (300, 1500)
    assert f["z_pause_mean_ms"] == pytest.approx(0) and s["z_pause_mean_ms"] == pytest.approx(0)


def test_burst_of_errors_is_high_but_clipped(test_db):
    uid = _user(test_db, "u")
    test_db.add(models.Session(id="s", user_id=uid))
    _typing(test_db, "s", 0, 400, pause_ms=800)
    for k in range(20):  # 20 compile errors in the last 10 s; none in the baseline
        test_db.add(models.Event(session_id="s", ts_ms=391_000 + k * 400, name="compile_error", payload={}))
    test_db.commit()
    f = LoadFeatures(test_db).at("s", uid, 399_000)
    assert f["z_compile_errors"] == Z_CLIP
    # 3 min at the 10 s baseline: 20 errors / 18 = 1.1 per 10 s, against a floor of 0.5
    assert 0 < f["z_compile_errors_180s"] < Z_CLIP
    assert f["z_pause_mean_ms"] == pytest.approx(0)
    assert f["z_gaze_on_screen"] == 0  # no webcam: nothing measured, not "looking away"


def test_baseline_comes_from_the_persons_first_session(test_db):
    uid = _user(test_db, "u")
    test_db.add_all([models.Session(id="first", user_id=uid), models.Session(id="second", user_id=uid)])
    _typing(test_db, "first", 0, 300, pause_ms=500)
    _typing(test_db, "second", 10_000_000, 300, pause_ms=1000)
    test_db.commit()
    f = LoadFeatures(test_db).at("second", uid, 10_200_000)
    assert f["baseline_ready"] == 1
    assert f["z_pause_mean_ms"] == pytest.approx(5.0)  # (1000 - 500) / floor 100


def test_heuristic_still_reads_the_10s_window(client, test_db):
    client.post("/sessions", json={"session_id": "h"})
    for k in range(3):
        test_db.add(models.Event(session_id="h", ts_ms=95_000 + k, name="compile_error", payload={}))
    test_db.add(models.Event(session_id="h", ts_ms=20_000, name="wrong_answer", payload={}))
    test_db.commit()
    est = client.get("/load/h", params={"end_ts_ms": 100_000, "use_ml": False}).json()
    feat = SessionWindows(test_db, "h").features(100_000)
    assert est["load_score"] == pytest.approx(heuristic_load_score(feat)[0])


def test_training_rows_match_live_features(client, test_db):
    from app.training_data import COLUMNS, build_rows
    client.post("/sessions", json={"session_id": "t"})
    _typing(test_db, "t", 0, 300, pause_ms=700)
    test_db.add(models.EffortLabel(session_id="t", ts_ms=250_000, rating_1_7=7))
    test_db.commit()
    [row] = build_rows(test_db)
    assert list(row) == COLUMNS
    assert row["participant"] == client.user.id and row["effort"] == 1.0
    live = LoadFeatures(test_db).at("t", client.user.id, 250_000)
    assert {c: row[c] for c in FEATURE_COLUMNS} == live


def test_sequences_end_at_the_label(client, test_db, tmp_path):
    import numpy as np

    from app.training_data import SEQ_FEATURES, SEQ_STEPS, write_csv
    client.post("/sessions", json={"session_id": "q"})
    _typing(test_db, "q", 0, 300, pause_ms=700)
    test_db.add(models.Event(session_id="q", ts_ms=245_000, name="compile_error", payload={}))
    test_db.add(models.EffortLabel(session_id="q", ts_ms=250_000, rating_1_7=4))
    test_db.commit()
    assert write_csv(test_db, tmp_path / "d.csv", tmp_path / "s.npz") == 1
    data = np.load(tmp_path / "s.npz")
    assert data["X"].shape == (1, SEQ_STEPS, len(SEQ_FEATURES))
    col = list(data["features"]).index("compile_errors")
    assert data["X"][0, -1, col] == 1 and data["X"][0, :-1, col].sum() == 0  # only the last step
