"""Instructor hotspots: class aggregates, k-anonymous, instructor role and above."""
from app import instructor, models


def _learner(db, make_client, sid, pid, *, wrong: int, solved: bool, hint: bool = False,
             error_type: str | None = None):
    """A student session on one problem: ``wrong`` wrong answers 5 s apart, then maybe a solve."""
    c = make_client("student")
    db.add(models.Session(id=sid, user_id=c.user.id))
    db.add(models.Event(session_id=sid, ts_ms=0, name="problem_start", payload={"problem_id": pid}))
    t = 5_000
    for _ in range(wrong):
        db.add(models.Event(session_id=sid, ts_ms=t, name="wrong_answer",
                            payload={"problem_id": pid, "tests_passed": 0, "tests_total": 3}))
        db.add(models.Submission(session_id=sid, problem_id=pid, code="x", correct=False))
        if error_type:
            db.add(models.Event(session_id=sid, ts_ms=t + 1, name="compile_error",
                                payload={"problem_id": pid, "mode": "submit", "error_type": error_type}))
        t += 5_000
    if hint:
        db.add(models.Event(session_id=sid, ts_ms=t, name="hint_open", payload={"hint_id": "h1", "problem_id": pid}))
    if solved:
        db.add(models.Submission(session_id=sid, problem_id=pid, code="x", correct=True))
        db.add(models.Event(session_id=sid, ts_ms=t + 1_000, name="correct_answer",
                            payload={"problem_id": pid, "tests_passed": 3, "tests_total": 3}))
    db.commit()
    return c


def _class(db, make_client):
    # max_two: 6 learners thrash with syntax errors, 2 solve it, all take hints.
    for i in range(6):
        _learner(db, make_client, f"hard-{i}", "max_two", wrong=8, solved=i < 2, hint=True,
                 error_type="SyntaxError")
    # sum_two: 5 learners solve it at once.
    for i in range(5):
        _learner(db, make_client, f"easy-{i}", "sum_two", wrong=0, solved=True)
    # is_even: only 2 learners, so it is withheld.
    for i in range(2):
        _learner(db, make_client, f"few-{i}", "is_even", wrong=6, solved=False)


def test_hotspots_rank_and_explain(make_client, test_db):
    _class(test_db, make_client)
    data = make_client("instructor").get("/instructor/hotspots").json()
    assert data["min_learners"] == instructor.K_MIN
    assert data["withheld_items"] == 1
    ids = [p["problem_id"] for p in data["problems"]]
    assert ids[0] == "max_two" and "is_even" not in ids

    hard = data["problems"][0]
    assert hard["learners"] == 6
    assert hard["overload_rate"] == 1.0 and hard["median_minutes"] > 0
    assert hard["solve_rate"] == round(2 / 6, 3)
    assert hard["median_attempts"] == 8  # 9 for the two solvers, 8 for the rest
    assert hard["hint_rate"] == 1.0
    assert hard["top_error"] == {"type": "SyntaxError", "count": 48, "share": 1.0}
    codes = {r["code"] for r in hard["reasons"]}
    assert {"unsolved", "attempts", "hints", "error"} <= codes
    assert all(r["text"] and r["suggest"] for r in hard["reasons"])

    easy = next(p for p in data["problems"] if p["problem_id"] == "sum_two")
    assert easy["solve_rate"] == 1.0 and easy["median_attempts"] == 1
    assert easy["reasons"] == [] and (easy["overload_rate"] or 0) < hard["overload_rate"]


def test_hotspots_count_only_students(make_client, test_db):
    for i in range(5):
        c = make_client("researcher")
        test_db.add(models.Session(id=f"staff-{i}", user_id=c.user.id))
        test_db.add(models.Submission(session_id=f"staff-{i}", problem_id="sum_two", code="x", correct=True))
    test_db.commit()
    data = make_client("instructor").get("/instructor/hotspots").json()
    assert data["problems"] == [] and data["sessions"] == 0


def test_overload_rate_uses_each_learners_high_share():
    p = {"overload_rate": 0.6, "solve_rate": 0.9, "median_attempts": 1, "hint_rate": 0.0, "top_error": None}
    reasons = instructor._reasons(p)
    assert [r["code"] for r in reasons] == ["overload"]
    assert reasons[0]["text"] == "60% of learners were overloaded on it"


def test_hotspots_access(make_client, student_client, anon_client):
    assert anon_client.get("/instructor/hotspots").status_code == 401
    assert student_client.get("/instructor/hotspots").status_code == 403
    for role in ("instructor", "researcher", "admin"):
        assert make_client(role).get("/instructor/hotspots").status_code == 200
    # Instructors don't get learner-level research data.
    assert make_client("instructor").get("/analytics/sessions").status_code == 403


def test_admin_can_grant_instructor(admin_client, student_client):
    uid = student_client.user.id
    r = admin_client.put(f"/admin/users/{uid}/role", json={"role": "instructor"})
    assert r.status_code == 200 and r.json()["role"] == "instructor"
