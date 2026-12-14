import random
from collections import Counter

import pytest

from app import experiments, models
from app.routers.problems_router import _current_load_label
from tests.events import ev

TWO_ARMS = {"variants": {
    "control": {"sequencing": "fixed", "show_load": False},
    "adaptive": {"sequencing": "ml", "show_load": True},
}}


def _experiment(client, config=TWO_ARMS, name="pilot"):
    r = client.post("/experiments", json={"name": name, "config": config})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _start(c, sid):
    r = c.post("/sessions", json={"session_id": sid, "consent_telemetry": True})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("config", [
    {"weights": {"a": 50, "b": 50}},                          # old shape
    {"variants": {"only": {}}},                               # one arm
    {"variants": {"a": {"sequencing": "random"}, "b": {}}},   # unknown policy
    {"variants": {"A B": {}, "b": {}}},                       # bad name
    {"variants": {"a": {"weight": 0}, "b": {}}},
])
def test_invalid_configs_are_refused(client, config):
    assert client.post("/experiments", json={"name": "x", "config": config}).status_code == 422


def test_choose_variant_balances_and_respects_weights():
    rng = random.Random(7)
    counts: Counter = Counter()
    for _ in range(90):
        counts[experiments.choose_variant(counts, {"a": 1, "b": 1, "c": 1}, rng)] += 1
    assert counts == {"a": 30, "b": 30, "c": 30}
    counts = Counter()
    for _ in range(30):
        counts[experiments.choose_variant(counts, {"a": 2, "b": 1}, rng)] += 1
    assert counts == {"a": 20, "b": 10}


def test_no_experiment_means_default_behaviour(student_client, test_db):
    assert _start(student_client, "s-none")["show_load"] is True
    assert test_db.query(models.ExperimentAssignment).count() == 0


def test_assignment_is_per_user_and_stable(client, make_client, test_db):
    exp_id = _experiment(client)
    learners = [make_client("student") for _ in range(6)]
    for i, c in enumerate(learners):
        first = _start(c, f"s{i}-1")
        again = _start(c, f"s{i}-2")
        assert first["show_load"] == again["show_load"]  # same arm across sessions
    rows = test_db.query(models.ExperimentAssignment).filter_by(experiment_id=exp_id).all()
    assert len(rows) == 6  # one per user, not per session
    assert Counter(r.variant for r in rows) == {"control": 3, "adaptive": 3}  # balanced
    assert {r.stratum for r in rows} == {experiments.NO_PRETEST}
    by_user = {r.user_id: r.variant for r in rows}
    for c in learners:
        expected = by_user[c.user.id] == "adaptive"
        assert _start(c, f"x-{c.user.id}")["show_load"] is expected


def test_exposures_are_logged_when_the_variant_acts(client, student_client, test_db):
    _experiment(client)
    _start(student_client, "exp-s")
    assert student_client.get("/problems/next/exp-s").status_code == 200
    surfaces = [x.surface for x in test_db.query(models.ExperimentExposure).order_by(models.ExperimentExposure.id)]
    assert surfaces == ["session", "sequencing"]


def test_sequencing_follows_the_variant(student_client, test_db):
    _start(student_client, "load-s")
    student_client.post("/events/batch", json={
        "session_id": "load-s", "schema_version": 3,
        "events": [ev("compile_error", 9_000) for _ in range(4)] + [ev("wrong_answer", 9_500) for _ in range(3)],
    })
    assert _current_load_label(test_db, "load-s", "heuristic") == "HIGH"
    assert _current_load_label(test_db, "load-s", "fixed") is None


def test_stopping_an_experiment_stops_new_assignments(client, student_client, test_db):
    exp_id = _experiment(client)
    assert client.patch(f"/experiments/{exp_id}", json={"active": False}).json()["active"] is False
    assert _start(student_client, "after-stop")["show_load"] is True
    assert test_db.query(models.ExperimentAssignment).count() == 0
    assert student_client.patch(f"/experiments/{exp_id}", json={"active": True}).status_code == 403


def test_results_count_participants_sessions_exposures_and_submissions(client, make_client):
    exp_id = _experiment(client)
    for i in range(4):
        c = make_client("student")
        _start(c, f"r{i}")
        c.post("/problems/submit", json={
            "session_id": f"r{i}", "problem_id": "sum_two", "code": "function sum(a, b) { return a + b; }",
        })
    v = client.get(f"/experiments/{exp_id}/results").json()["variants"]
    assert {k: v[k]["participants"] for k in v} == {"control": 2, "adaptive": 2}
    assert all(v[k]["sessions"] == 2 and v[k]["total_submissions"] == 2 for k in v)
    assert all(v[k]["exposures"] >= 2 for k in v)


def test_user_level_rows_are_exported_and_deleted(client, student_client, test_db):
    _experiment(client)
    _start(student_client, "priv-s")
    data = student_client.get("/me/data").json()
    assert len(data["experiment_assignments"]) == 1
    assert data["experiment_exposures"][0]["surface"] == "session"
    student_client.delete("/me/data")
    uid = student_client.user.id
    assert test_db.query(models.ExperimentAssignment).filter_by(user_id=uid).count() == 0
    assert test_db.query(models.ExperimentExposure).filter_by(user_id=uid).count() == 0
