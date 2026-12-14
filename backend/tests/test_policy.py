"""Learner model (app/learner_model.py) and instructional policy (app/policy.py)."""

import shutil

import numpy as np
import pytest

from app import learner_model as lm
from app import models, policy
from app.problems import get_problem

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")
SUM = "function sum(a, b) { return a + b; }"


def _user(db, email="lm@example.com"):
    u = models.User(email=email, password_hash="x", display_name="L")
    db.add(u)
    db.flush()
    return u


# --- learner model ---------------------------------------------------------

def test_elo_moves_toward_the_evidence_and_by_less_when_expected(test_db):
    u = _user(test_db)
    easy, hard = get_problem("sum_two"), get_problem("min_coins")
    after_easy = lm.update(test_db, u.id, easy, True)["functions_arithmetic"]
    assert after_easy > 0.5
    v = _user(test_db, "v@example.com")
    after_hard = lm.update(test_db, v.id, hard, True)[hard["skills"][0]]
    # Solving a hard item is more surprising, so it moves mastery further.
    assert after_hard - 0.5 > after_easy - 0.5
    w = _user(test_db, "w@example.com")
    assert lm.update(test_db, w.id, easy, False)["functions_arithmetic"] < 0.5


def test_secondary_skills_move_half_as_far(test_db):
    u = _user(test_db)
    out = lm.update(test_db, u.id, get_problem("is_even"), True)  # main: functions_arithmetic
    main, second = out["functions_arithmetic"], out["conditionals"]
    theta = [np.log(m / (1 - m)) + lm.item_b(3) for m in (main, second)]
    assert theta[1] == pytest.approx(theta[0] * lm.SECONDARY_WEIGHT)
    assert lm.k_for(0) == lm.K_START and lm.k_for(1000) == lm.K_MIN


def test_support_discounts_the_evidence(test_db):
    u, v = _user(test_db), _user(test_db, "v2@example.com")
    p = get_problem("sum_two")
    unaided = lm.update(test_db, u.id, p, True, support=0.0)["functions_arithmetic"]
    helped = lm.update(test_db, v.id, p, True, support=0.6)["functions_arithmetic"]
    assert 0.5 < helped < unaided
    assert lm.update(test_db, v.id, p, True, support=1.0)["functions_arithmetic"] == pytest.approx(helped)


def test_bands_and_states(test_db):
    assert [lm.band(m) for m in (0.1, 0.5, 0.9)] == ["low", "mid", "high"]
    u = _user(test_db)
    states = lm.states(test_db, u.id)
    assert set(states) == set(lm.SKILLS) and all(s.mastery == 0.5 and s.attempts == 0 for s in states.values())


# --- policy ---------------------------------------------------------------

def test_rules_follow_the_roadmap_table():
    assert policy.candidates("HIGH", "low") == ["worked_example", "parsons"]
    assert policy.candidates("HIGH", "mid") == ["subgoals", "hint"]
    assert policy.candidates("LOW", "high") == ["harder"]
    assert policy.candidates("MED", "low") == ["continue"]
    assert policy.candidates(None, "high") == ["continue"]


def test_thompson_prefers_the_better_move_and_reports_its_propensity():
    rng = np.random.default_rng(0)
    post = {"worked_example": (40, 10), "parsons": (10, 40)}
    picks = [policy.thompson(["worked_example", "parsons"], post, rng) for _ in range(200)]
    assert sum(a == "worked_example" for a, _ in picks) > 190
    a, p = picks[0]
    assert a == "worked_example" and p > 0.95
    # No data: both moves equally likely.
    _, p0 = policy.thompson(["worked_example", "parsons"], {}, rng)
    assert 0.4 < p0 < 0.6
    assert policy.thompson(["harder"], {}, rng) == ("harder", 1.0)


def _session(client, sid):
    client.post("/sessions", json={"session_id": sid, "consent_telemetry": True, "consent_webcam": False})


def test_decide_logs_the_move_and_the_next_submission_rewards_it(client, test_db, monkeypatch):
    _session(client, "pol-s")
    # Force HIGH load so the rules choose a support move.
    monkeypatch.setattr("app.predictions.serve", lambda *a, **k: type("E", (), {"label": "HIGH"})())
    d = client.post("/policy/decide", json={"session_id": "pol-s", "problem_id": "min_coins",
                                            "trigger": "wrong_answer"}).json()
    assert d["load_label"] == "HIGH" and d["mastery_band"] == "mid"
    assert (d["action"], d["item_type"], d["propensity"], d["policy"]) == ("subgoals", "subgoals", 1.0, "rules")
    row = test_db.get(models.PolicyDecision, d["decision_id"])
    assert row.context == "HIGH:mid" and row.candidates == ["subgoals", "hint"] and row.reward is None

    assert policy.reward_open(test_db, "pol-s", True) == 1
    assert row.reward == 1 and policy.reward_open(test_db, "pol-s", False) == 0


@needs_node
def test_submissions_update_mastery_and_reward_open_decisions(client, test_db):
    _session(client, "pol-sub")
    d = client.post("/policy/decide", json={"session_id": "pol-sub", "problem_id": "sum_two"}).json()
    r = client.post("/problems/submit", json={"session_id": "pol-sub", "problem_id": "sum_two", "code": SUM}).json()
    assert r["correct"] and r["mastery"]["functions_arithmetic"] > 0.5
    assert test_db.get(models.PolicyDecision, d["decision_id"]).reward == 1
    mastery = {m["skill"]: m for m in client.get("/me/mastery").json()}
    assert mastery["functions_arithmetic"]["attempts"] == 1
    assert mastery["functions_arithmetic"]["title"]
    assert mastery["recursion"]["mastery"] == 0.5


@needs_node
def test_a_worked_example_in_view_discounts_the_mastery_gain(client, make_client):
    other = make_client("student")
    _session(client, "pol-a")
    _session(other, "pol-b")
    other.get("/problems/sum_two/as/worked", params={"session_id": "pol-b"})
    a = client.post("/problems/submit", json={"session_id": "pol-a", "problem_id": "sum_two", "code": SUM}).json()
    b = other.post("/problems/submit", json={"session_id": "pol-b", "problem_id": "sum_two", "code": SUM}).json()
    assert a["mastery"]["functions_arithmetic"] > 0.5
    assert b["mastery"]["functions_arithmetic"] == pytest.approx(0.5)  # the full solution was in view


def test_policy_off_never_acts(client, test_db, monkeypatch):
    from app import experiments
    monkeypatch.setattr(experiments, "DEFAULT_VARIANT", experiments.VariantConfig(policy="off"))
    monkeypatch.setattr("app.predictions.serve", lambda *a, **k: type("E", (), {"label": "HIGH"})())
    _session(client, "pol-off")
    d = client.post("/policy/decide", json={"session_id": "pol-off", "problem_id": "min_coins"}).json()
    assert (d["action"], d["policy"], d["candidates"]) == ("continue", "off", ["continue"])


def test_bandit_variant_logs_a_propensity_below_one(client, test_db, monkeypatch):
    from app import experiments
    monkeypatch.setattr(experiments, "DEFAULT_VARIANT", experiments.VariantConfig(policy="bandit"))
    monkeypatch.setattr("app.predictions.serve", lambda *a, **k: type("E", (), {"label": "HIGH"})())
    _session(client, "pol-band")
    d = client.post("/policy/decide", json={"session_id": "pol-band", "problem_id": "min_coins"}).json()
    assert d["policy"] == "bandit" and d["action"] in ("subgoals", "hint") and 0.3 < d["propensity"] < 0.7


def test_decide_needs_an_owned_session_and_a_real_problem(client, student_client):
    _session(client, "pol-own")
    foreign = {"session_id": "pol-own", "problem_id": "sum_two"}
    assert student_client.post("/policy/decide", json=foreign).status_code == 404
    assert client.post("/policy/decide", json={"session_id": "pol-own", "problem_id": "nope"}).status_code == 404


def test_ips_report_recovers_the_value_of_the_rules(test_db):
    """Simulated bandit logs: IPS of 'always the first move' matches its true reward rate."""
    u = _user(test_db)
    test_db.add(models.Session(id="ips-s", user_id=u.id))
    rng = np.random.default_rng(1)
    true = {"worked_example": 0.8, "parsons": 0.4}
    for _ in range(3000):
        a = "worked_example" if rng.random() < 0.3 else "parsons"  # logging policy: 30 / 70
        test_db.add(models.PolicyDecision(
            session_id="ips-s", user_id=u.id, problem_id="min_coins", skill="dynamic_programming", ts_ms=1,
            trigger="manual", load_label="HIGH", mastery=0.2, context="HIGH:low", policy="bandit",
            candidates=["worked_example", "parsons"], action=a, propensity=0.3 if a == "worked_example" else 0.7,
            reward=int(rng.random() < true[a])))
    test_db.flush()
    rep = policy.ips_report(test_db)
    assert rep["n"] == 3000
    assert rep["estimates"]["rules"]["ips"] == pytest.approx(0.8, abs=0.06)
    assert rep["estimates"]["always_parsons_when_allowed"]["snips"] == pytest.approx(0.4, abs=0.05)
    assert rep["logged_value"] == pytest.approx(0.3 * 0.8 + 0.7 * 0.4, abs=0.04)


def test_policy_report_endpoint_is_for_researchers(client, student_client):
    assert client.get("/analytics/policy").json()["n"] == 0
    assert student_client.get("/analytics/policy").status_code == 403


@needs_node
def test_mastery_and_decisions_are_exported_and_deleted(client, test_db):
    _session(client, "pol-priv")
    client.post("/policy/decide", json={"session_id": "pol-priv", "problem_id": "sum_two"})
    client.post("/problems/submit", json={"session_id": "pol-priv", "problem_id": "sum_two", "code": SUM})
    data = client.get("/me/data").json()
    assert data["skill_mastery"][0]["skill"] == "functions_arithmetic"
    assert len(data["sessions"][0]["policy_decisions"]) == 1
    counts = client.delete("/me/data").json()
    assert test_db.query(models.SkillMastery).count() == 0
    assert test_db.query(models.PolicyDecision).count() == 0
    assert counts


def test_learner_response_and_policy_sourced_views_are_recorded(client, student_client, test_db):
    _session(client, "pol-resp")
    d = client.post("/policy/decide", json={"session_id": "pol-resp", "problem_id": "sum_two"}).json()
    assert client.post(f"/policy/decisions/{d['decision_id']}/response", json={"accepted": True}).json()["ok"]
    assert test_db.get(models.PolicyDecision, d["decision_id"]).accepted is True
    other = student_client.post(f"/policy/decisions/{d['decision_id']}/response", json={"accepted": False})
    assert other.status_code == 404
    client.get("/problems/sum_two/as/worked", params={"session_id": "pol-resp", "source": "policy"})
    assert test_db.query(models.ItemPresentation).filter_by(session_id="pol-resp").one().source == "policy"
