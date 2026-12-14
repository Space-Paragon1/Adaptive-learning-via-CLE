"""Guard against N+1 queries on research endpoints."""

from contextlib import contextmanager

from sqlalchemy import event

from app import models


@contextmanager
def count_queries(db):
    engine = db.get_bind()
    statements: list[str] = []

    def before(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", before)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", before)


def _seed(db, n_sessions=12, events_per=40, owner_id=None):
    for i in range(n_sessions):
        sid = f"s{i}"
        db.add(models.Session(id=sid, user_id=owner_id))
        for j in range(events_per):
            db.add(models.Event(session_id=sid, ts_ms=1_000 + j * 2_000, name="run_code", payload={}))
        db.add(models.Submission(session_id=sid, problem_id="sum_two", code="", correct=bool(i % 2)))
        db.add(models.EffortLabel(session_id=sid, ts_ms=5_000, rating_1_7=4))
        db.add(models.EffortLabel(session_id=sid, ts_ms=50_000, rating_1_7=5))
        db.add(models.ExperimentAssignment(session_id=sid, experiment_id="e1", variant="ab"[i % 2]))
    db.add(models.Experiment(id="e1", name="e", config={}))
    db.commit()


def test_sessions_summary_is_constant_queries(client, test_db):
    _seed(test_db, owner_id=client.user.id)
    with count_queries(test_db) as q:
        rows = client.get("/analytics/sessions").json()
    assert len(rows) == 12
    assert rows[0]["event_count"] == 40
    assert len(q) <= 4, q  # auth user lookup + one summary query (+ slack)


def test_timeline_is_constant_queries(client, test_db):
    _seed(test_db, n_sessions=1, events_per=200)  # ~400 s -> ~80 windows
    with count_queries(test_db) as q:
        points = client.get("/analytics/sessions/s0/timeline").json()["points"]
    assert len(points) > 50
    assert len(q) <= 7, len(q)  # user, 2 for the windows, session owner, 2 for the baseline (+ slack)


def test_feature_correlations_one_load_per_session(client, test_db):
    _seed(test_db)  # 12 sessions x 2 labels
    with count_queries(test_db) as q:
        data = client.get("/analytics/feature_correlations").json()
    assert data["sample_size"] == 24
    assert len(q) <= 1 + 1 + 2 * 12 + 1, len(q)  # user, labels, 2 per session


def test_ab_results_is_constant_queries(client, test_db):
    _seed(test_db)
    with count_queries(test_db) as q:
        variants = client.get("/analytics/ab_results").json()["variants"]
    assert variants["a"]["sessions"] == 6 and variants["b"]["sessions"] == 6
    assert variants["b"]["correct_submissions"] == 6
    assert len(q) <= 5, len(q)  # user + 4 grouped queries, whatever the size


def test_experiment_results_is_constant_queries(client, test_db):
    _seed(test_db)
    with count_queries(test_db) as q:
        data = client.get("/experiments/e1/results").json()
    assert data["variants"]["a"]["total_submissions"] == 6
    assert len(q) <= 10, len(q)  # user + experiment + 4 grouped + 2 study outcomes + 2 balance
