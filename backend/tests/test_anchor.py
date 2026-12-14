from app import anchor, models
from app.problems import get_problem
from app.reference_solutions import REFERENCE_SOLUTIONS
from tests.test_study import STUDY, _take_test

ANCHORED = {**STUDY, "study": {"learning_minutes": 0, "anchor_pairs": 2}}


def _experiment(client, config=ANCHORED):
    r = client.post("/experiments", json={"name": "anchor", "config": config})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _learning(c, sid="a-s"):
    _take_test(c, 3)
    assert c.post("/sessions", json={"session_id": sid}).status_code == 200
    return sid


# --- the plan --------------------------------------------------------------

def test_plan_is_counterbalanced_and_uses_known_difficulties():
    orders = set()
    for i in range(40):
        p = anchor.plan(f"user-{i}", "exp", 2)
        conds = [c for c, _ in p]
        assert conds in (["easy", "hard", "hard", "easy"], ["hard", "easy", "easy", "hard"])
        orders.add(tuple(conds))
        assert all(get_problem(pid)["difficulty"] == (1 if c == "easy" else 4) for c, pid in p)
        assert len({pid for _, pid in p}) == 4
        assert p == anchor.plan(f"user-{i}", "exp", 2)  # fixed per person
    assert len(orders) == 2
    assert len(anchor.plan("u", "e", 3)) == 6 and anchor.plan("u", "e", 0) == []


# --- serving ---------------------------------------------------------------

def test_anchor_block_comes_first_then_normal_sequencing(client, student_client, clock, test_db):
    _experiment(client)
    c = student_client
    sid = _learning(c)
    planned = anchor.plan(c.user.id, test_db.query(models.Experiment).one().id, 2)

    first = c.get(f"/problems/next/{sid}").json()
    assert first["id"] == planned[0][1]
    assert first["move_on_at_ms"] == clock.ms + anchor.TRIAL_CAP_MS
    # Until solved or timed out, the same trial is served (e.g. after a reload).
    clock.ms += 60_000
    assert c.get(f"/problems/next/{sid}").json()["id"] == planned[0][1]

    # Solving it moves to the next trial, and submit and next agree.
    r = c.post("/problems/submit", json={"session_id": sid, "problem_id": planned[0][1],
                                         "code": REFERENCE_SOLUTIONS[planned[0][1]]}).json()
    assert r["correct"] and r["next_problem_id"] == planned[1][1]
    assert c.get(f"/problems/next/{sid}").json()["id"] == planned[1][1]

    # Not solved: after the cap the learner can move on.
    clock.ms += anchor.TRIAL_CAP_MS
    assert c.get(f"/problems/next/{sid}").json()["id"] == planned[2][1]
    clock.ms += anchor.TRIAL_CAP_MS
    assert c.get(f"/problems/next/{sid}").json()["id"] == planned[3][1]
    clock.ms += anchor.TRIAL_CAP_MS
    after = c.get(f"/problems/next/{sid}").json()
    assert after["move_on_at_ms"] is None  # the block is over

    rows = test_db.query(models.AnchorTrial).order_by(models.AnchorTrial.position).all()
    assert [r.outcome for r in rows] == ["solved", "timeout", "timeout", "timeout"]
    assert [r.condition for r in rows] == [cond for cond, _ in planned]


def test_no_anchor_outside_a_study_or_when_off(client, student_client):
    _experiment(client, {**STUDY, "study": {"learning_minutes": 0}})
    sid = _learning(student_client)
    assert student_client.get(f"/problems/next/{sid}").json()["move_on_at_ms"] is None


def test_anchor_trials_are_exported_and_deleted(client, student_client, test_db):
    _experiment(client)
    sid = _learning(student_client)
    student_client.get(f"/problems/next/{sid}")
    assert len(student_client.get("/me/data").json()["anchor_trials"]) == 1
    student_client.delete("/me/data")
    assert test_db.query(models.AnchorTrial).count() == 0


# --- validity analysis -----------------------------------------------------

def _seed_trials(test_db, exp_id, user_id, sid, easy_wrong, hard_wrong, paas=None):
    """Two trials (easy at 0-60 s, hard at 60-120 s) with wrong answers every 5 s at the given rates."""
    test_db.add(models.Session(id=sid, user_id=user_id))
    for pos, (cond, start, wrong) in enumerate((("easy", 0, easy_wrong), ("hard", 60_000, hard_wrong))):
        test_db.add(models.AnchorTrial(experiment_id=exp_id, user_id=user_id, session_id=sid, position=pos,
                                       problem_id="sum_two", condition=cond, started_at_ms=start,
                                       ended_at_ms=start + 60_000, outcome="solved"))
        for k, t in enumerate(range(start + 5_000, start + 60_001, 5_000)):
            name = "wrong_answer" if k < wrong else "keystroke_batch"
            test_db.add(models.Event(session_id=sid, ts_ms=t, name=name, payload={"problem_id": "sum_two"}))
        if paas:
            test_db.add(models.EffortProbe(session_id=sid, ts_ms=start + 59_000, rating_1_9=paas[pos],
                                           trigger="after_problem", window_ms=60_000))
    test_db.commit()


def test_validity_detects_a_load_difference(client, make_client, test_db):
    exp_id = _experiment(client)

    def predict(feat):  # stand-in model: load rises with wrong answers in the window
        score = min(1.0, feat["wrong"] / 2)
        return score, 0.9, "HIGH" if score > 0.6 else "LOW", None

    for i, (e, h) in enumerate(((0, 10), (1, 12), (0, 8))):
        u = make_client("student")
        _seed_trials(test_db, exp_id, u.user.id, f"v{i}", e, h, paas=(3, 7))
    v = anchor.validity(test_db, exp_id, predict=predict)
    assert v["participants"] == 3 and v["trials"] == {"easy": 3, "hard": 3}
    assert v["load"]["n"] == 3 and v["load"]["mean_diff"] > 0.3
    assert v["load"]["share_hard_higher"] == 1.0 and v["load"]["auc"] == 1.0
    assert v["self_report"]["mean_diff"] == 0.5  # Paas 3 vs 7 on 0..1


def test_validity_endpoint_is_for_researchers(client, student_client):
    exp_id = _experiment(client)
    r = client.get(f"/analytics/anchor?experiment_id={exp_id}").json()
    assert r["participants"] == 0 and r["load"]["n"] == 0
    assert student_client.get(f"/analytics/anchor?experiment_id={exp_id}").status_code == 403
