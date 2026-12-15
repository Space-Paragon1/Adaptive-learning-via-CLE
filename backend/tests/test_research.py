import pytest

from app import models, research
from app.study_instruments import ASSESSMENT_MAX
from tests.test_study import STUDY, TLX, _take_test


def _experiment(client, config):
    r = client.post("/experiments", json={"name": "x", "config": config})
    assert r.status_code == 200, r.text
    return r.json()["id"]


# --- statistics ------------------------------------------------------------

def test_hedges_g():
    assert research.hedges_g([1, 2, 3], [1, 2, 3]) == 0.0
    # d = (4 - 2) / 1 = 2, times J = 1 - 3 / (4 * 6 - 9) = 0.8
    assert research.hedges_g([3, 4, 5], [1, 2, 3]) == pytest.approx(1.6)
    assert research.hedges_g([1], [1, 2]) is None
    assert research.hedges_g([2, 2], [1, 1]) is None  # no spread: undefined


def test_sample_ratio_mismatch():
    assert research.srm_p_value({"a": 50, "b": 50}, {"a": 1, "b": 1}) == 1.0
    assert research.srm_p_value({"a": 100, "b": 50}, {"a": 2, "b": 1}) == 1.0  # matches the weights
    assert research.srm_p_value({"a": 80, "b": 20}, {"a": 1, "b": 1}) < 0.01
    assert research.srm_p_value({}, {"a": 1, "b": 1}) is None


# --- balance in the results ------------------------------------------------

def test_results_report_balance(client, make_client):
    exp_id = _experiment(client, {**STUDY, "study": {"learning_minutes": 0}})
    for score in (1, 2, 1, 2, ASSESSMENT_MAX - 1, ASSESSMENT_MAX):  # four low, two high: each band splits evenly
        c = make_client("student")
        _take_test(c, score)
        assert c.post("/sessions", json={"session_id": f"s-{c.user.id}"}).status_code == 200
    b = client.get(f"/experiments/{exp_id}/results").json()["balance"]
    assert b["participants"] == {"control": 3, "adaptive": 3}
    assert b["expected_share"] == {"control": 0.5, "adaptive": 0.5}
    assert b["srm_p_value"] == 1.0 and b["srm_suspected"] is False
    # Minimisation within pre-test bands: each band split evenly.
    assert b["strata"] == {"pretest_low": {"control": 2, "adaptive": 2},
                           "pretest_high": {"control": 1, "adaptive": 1}}
    assert {v["n"] for v in b["pretest"].values()} == {3}
    g = b["pretest_max_smd"]["g"]
    expected = "equivalent" if abs(g) <= 0.05 else "adjust_for_pretest" if abs(g) <= 0.25 else "not_equivalent"
    assert b["pretest_verdict"] == expected
    assert set(b["pretest_max_smd"]["arms"]) == {"control", "adaptive"}


def test_balance_without_data(client):
    exp_id = _experiment(client, {"variants": {"a": {}, "b": {}}})
    results = client.get(f"/experiments/{exp_id}/results").json()
    # Arms nobody is in yet are still listed.
    assert {v: r["participants"] for v, r in results["variants"].items()} == {"a": 0, "b": 0}
    b = results["balance"]
    assert b["participants"] == {"a": 0, "b": 0}
    assert b["srm_p_value"] is None and b["pretest_verdict"] == "not_enough_data"


def test_learning_gain_has_a_confidence_interval(client, make_client, clock):
    exp_id = _experiment(client, {"variants": {"a": {"weight": 1}, "b": {"weight": 1}},
                                  "study": {"learning_minutes": 0}})
    for pre, post in ((2, 4), (2, 5), (3, 6), (1, 2)):
        c = make_client("student")
        _take_test(c, pre)
        c.post("/sessions", json={"session_id": f"g-{c.user.id}"})
        c.post("/study/learning/finish")
        c.post("/study/tlx", json={"answers": TLX})
        _take_test(c, post)
    outcomes = [v["study"] for v in client.get(f"/experiments/{exp_id}/results").json()["variants"].values()]
    for o in outcomes:
        assert o["normalized_gain_n"] == 2
        lo, hi = o["normalized_gain_ci95"]
        assert lo <= o["normalized_gain_mean"] <= hi


def test_experiment_list(client, student_client):
    first = _experiment(client, {"variants": {"a": {}, "b": {}}})
    second = _experiment(client, STUDY)
    rows = client.get("/experiments").json()
    assert [r["id"] for r in rows] == [second, first]
    assert rows[0]["study"] is True and rows[1]["study"] is False
    assert all(r["participants"] == 0 for r in rows)
    assert student_client.get("/experiments").status_code == 403


# --- per-problem load ------------------------------------------------------

def _events(db, sid, user_id, spec):
    """spec: (ts_ms, name, problem_id or None)."""
    db.add(models.Session(id=sid, user_id=user_id))
    for ts, name, pid in spec:
        payload = {"problem_id": pid} if pid else {}
        db.add(models.Event(session_id=sid, ts_ms=ts, name=name, payload=payload))
    db.commit()


def test_problem_load_attributes_samples_to_the_current_problem(client, make_client, test_db):
    learner = make_client("student")
    spec = [(0, "problem_start", "sum_two")] + [(t, "keystroke_batch", None) for t in range(5_000, 30_001, 5_000)]
    spec += [(31_000, "problem_start", "max_two")]
    spec += [(t, "wrong_answer", "max_two") for t in range(35_000, 60_001, 5_000)]
    # A long idle gap, then more work on max_two: the gap isn't sampled.
    spec += [(200_000, "run_code", "max_two")]
    _events(test_db, "pl-1", learner.user.id, spec)

    data = client.get("/analytics/problem_load").json()
    assert data["columns"] == ["all"] and data["sessions"] == 1
    by_id = {p["problem_id"]: p for p in data["problems"]}
    assert set(by_id) == {"sum_two", "max_two"}
    assert by_id["sum_two"]["title"] == "Sum of Two Numbers"
    s, m = by_id["sum_two"]["cells"]["all"], by_id["max_two"]["cells"]["all"]
    assert s["samples"] == 3 and s["learners"] == 1          # 10, 20, 30 s
    assert m["samples"] == 4                                  # 40, 50, 60 s and once at 200 s
    # Repeated wrong answers read as more load than steady typing.
    assert m["mean_load"] > s["mean_load"]


def test_problem_load_by_arm(client, make_client, test_db):
    exp_id = _experiment(client, {"variants": {"a": {}, "b": {}}})
    arms = {}
    for i in range(2):
        c = make_client("student")
        assert c.post("/sessions", json={"session_id": f"arm-{i}"}).status_code == 200
        arms[f"arm-{i}"] = test_db.query(models.ExperimentAssignment).filter_by(user_id=c.user.id).one().variant
        for t in range(0, 30_001, 5_000):
            test_db.add(models.Event(session_id=f"arm-{i}", ts_ms=t, name="problem_start",
                                     payload={"problem_id": "sum_two"}))
    test_db.commit()
    other = make_client("student")  # not in the experiment: excluded
    _events(test_db, "outside", other.user.id, [(0, "problem_start", "sum_two"), (5_000, "run_code", "sum_two")])

    data = client.get(f"/analytics/problem_load?experiment_id={exp_id}").json()
    assert data["columns"] == ["a", "b", "all"] and data["sessions"] == 2
    cells = data["problems"][0]["cells"]
    assert cells["a"]["learners"] == 1 and cells["b"]["learners"] == 1 and cells["all"]["learners"] == 2
    assert cells["all"]["samples"] == cells["a"]["samples"] + cells["b"]["samples"]


def test_problem_load_needs_researcher(student_client):
    assert student_client.get("/analytics/problem_load").status_code == 403
