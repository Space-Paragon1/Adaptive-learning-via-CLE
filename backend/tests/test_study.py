import shutil
import subprocess

import pytest

from app import experiments, models, study
from app.study_instruments import ASSESSMENT_FORMS, ASSESSMENT_MAX, SUS_ITEMS, normalized_change, sus_score

STUDY = {
    "variants": {"control": {"sequencing": "fixed", "show_load": False}, "adaptive": {}},
    "study": {"learning_minutes": 10},
}
MIN = 60_000
TLX = {"mental": 70, "physical": 10, "temporal": 50, "performance": 30, "effort": 60, "frustration": 50}


def _experiment(client, config=STUDY):
    r = client.post("/experiments", json={"name": "study", "config": config})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _answers(c, correct: int):
    """Answer the current test with ``correct`` right answers (the rest wrong)."""
    r = c.get("/study/assessment")
    assert r.status_code == 200, r.text
    step = r.json()["step"]
    form = {item["id"]: item for f in ASSESSMENT_FORMS.values() for item in f}
    answers = {}
    for i, item in enumerate(r.json()["items"]):
        assert "answer" not in item  # never sent to the client
        key = form[item["id"]]["answer"]
        answers[item["id"]] = key if i < correct else (key + 1) % 4
    return step, answers


def _take_test(c, correct: int):
    step, answers = _answers(c, correct)
    r = c.post("/study/assessment", json={"step": step, "answers": answers})
    assert r.status_code == 200, r.text
    return r.json()


# --- instruments -----------------------------------------------------------

@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
@pytest.mark.parametrize("item", [i for f in ASSESSMENT_FORMS.values() for i in f], ids=lambda i: i["id"])
def test_every_answer_key_matches_what_the_code_prints(item):
    out = subprocess.run(["node", "-e", item["code"]], capture_output=True, text=True, timeout=10).stdout.strip()
    assert out == item["choices"][item["answer"]]
    assert len(set(item["choices"])) == 4


def test_forms_are_isomorphic():
    sizes = {f: len(items) for f, items in ASSESSMENT_FORMS.items()}
    assert set(sizes.values()) == {ASSESSMENT_MAX}
    for k in range(ASSESSMENT_MAX):
        prompts = {items[k]["prompt"] for items in ASSESSMENT_FORMS.values()}
        lines = {items[k]["code"].count("\n") for items in ASSESSMENT_FORMS.values()}
        assert len(prompts) == 1 and len(lines) == 1  # same idea, same shape


def test_sus_scoring():
    assert sus_score([5, 1] * 5) == 100.0
    assert sus_score([1, 5] * 5) == 0.0
    assert sus_score([3] * 10) == 50.0
    assert len(SUS_ITEMS) == 10
    with pytest.raises(ValueError):
        sus_score([3] * 9)


@pytest.mark.parametrize(("pre", "post", "expected"), [
    (2, 5, 0.75), (4, 2, -0.5), (3, 3, 0.0), (6, 6, None), (0, 0, None), (0, 6, 1.0),
])
def test_normalized_change(pre, post, expected):
    assert normalized_change(pre, post, 6) == expected


def test_forms_are_counterbalanced():
    pairs = [study.forms_for(f"user-{i}", "exp")["pretest"] for i in range(200)]
    assert 70 < pairs.count("A") < 130
    f = study.forms_for("u", "e")
    assert {f["pretest"], f["posttest"]} == {"A", "B"} and f["retention"] == "C"


# --- flow ------------------------------------------------------------------

def test_no_study_means_no_gate(student_client):
    assert student_client.get("/study/state").json() == {"enabled": False, "stage": None}
    assert student_client.post("/sessions", json={"session_id": "free"}).status_code == 200
    assert student_client.get("/study/assessment").status_code == 409


def test_full_flow_in_order(client, student_client, clock, test_db):
    exp_id = _experiment(client)
    c = student_client
    assert c.get("/study/state").json()["stage"] == "pretest"
    # No tutoring before the pre-test.
    r = c.post("/sessions", json={"session_id": "early"})
    assert r.status_code == 409 and r.json()["detail"] == "study_stage:pretest"

    state = _take_test(c, correct=2)
    assert state["stage"] == "learning"
    assert state["learning_ends_at_ms"] == clock.ms + 10 * MIN
    assert c.post("/sessions", json={"session_id": "learn"}).status_code == 200
    # Assigned after the pre-test, in its score band.
    a = test_db.query(models.ExperimentAssignment).filter_by(user_id=c.user.id).one()
    assert a.stratum == "pretest_low"

    # Learning can't end before the minimum time.
    assert c.post("/study/learning/finish").status_code == 409
    clock.ms += 10 * MIN
    assert c.post("/study/learning/finish").json()["stage"] == "tlx"
    # No tutoring after the learning phase.
    assert c.post("/sessions", json={"session_id": "late"}).status_code == 409
    assert c.post("/study/tlx", json={"answers": TLX}).json()["stage"] == "posttest"

    state = _take_test(c, correct=5)
    assert state["stage"] == "sus"
    r = c.post("/study/sus", json={"answers": [4, 2] * 5})
    assert r.status_code == 200 and r.json()["stage"] == "done"

    steps = {s.step: s for s in test_db.query(models.StudyStep).filter_by(user_id=c.user.id)}
    assert set(steps) == {"pretest", "learning", "tlx", "posttest", "sus"}
    assert steps["tlx"].score == 45.0
    assert {steps["pretest"].form, steps["posttest"].form} == {"A", "B"}
    assert (steps["pretest"].score, steps["posttest"].score, steps["sus"].score) == (2, 5, 75.0)

    results = client.get(f"/experiments/{exp_id}/results").json()
    outcome = results["variants"][a.variant]["study"]
    assert outcome["pretest_mean"] == round(2 / ASSESSMENT_MAX, 3)
    assert outcome["posttest_mean"] == round(5 / ASSESSMENT_MAX, 3)
    gain = normalized_change(2, 5, ASSESSMENT_MAX)  # (5 - 2) / (max - 2)
    assert outcome["normalized_gain_n"] == 1 and outcome["normalized_gain_mean"] == round(gain, 3)
    assert outcome["sus_mean"] == 75.0
    assert outcome["tlx_mean"] == 45.0


def test_steps_cannot_be_skipped_or_repeated(client, student_client):
    _experiment(client)
    c = student_client
    step, answers = _answers(c, 6)
    assert c.post("/study/assessment", json={"step": "posttest", "answers": answers}).status_code == 409
    assert c.post("/study/sus", json={"answers": [3] * 10}).status_code == 409
    assert c.post("/study/learning/finish").status_code == 409
    assert c.post("/study/assessment", json={"step": step, "answers": answers}).status_code == 200
    # Taking the pre-test again is refused.
    assert c.post("/study/assessment", json={"step": "pretest", "answers": answers}).status_code == 409


@pytest.mark.parametrize("answers", [
    {},                                   # nothing answered
    {"A1": 0},                            # incomplete
    {f"Z{i}": 0 for i in range(6)},       # another test's items
])
def test_incomplete_or_foreign_answers_are_refused(client, student_client, answers):
    _experiment(client)
    assert student_client.post("/study/assessment", json={"step": "pretest", "answers": answers}).status_code == 422


def test_answers_out_of_range_are_refused(client, student_client):
    _experiment(client)
    _, answers = _answers(student_client, 6)
    answers[next(iter(answers))] = 7
    assert student_client.post("/study/assessment", json={"step": "pretest", "answers": answers}).status_code == 422
    assert student_client.post("/study/sus", json={"answers": [6] * 10}).status_code == 422


def test_study_needs_consent(client, make_client):
    _experiment(client)
    c = make_client("student", consent=False)
    assert c.get("/study/assessment").status_code == 403


def test_retention_test_opens_after_the_delay(client, student_client, clock):
    _experiment(client, {**STUDY, "study": {"learning_minutes": 0, "retention_days": 7}})
    c = student_client
    _take_test(c, 3)
    c.post("/study/learning/finish")
    c.post("/study/tlx", json={"answers": TLX})
    _take_test(c, 4)
    assert c.post("/study/sus", json={"answers": [3] * 10}).json()["stage"] == "retention_wait"
    assert c.get("/study/assessment").status_code == 409
    clock.ms += 7 * 86_400_000
    assert c.get("/study/state").json()["stage"] == "retention"
    assert {i["id"][0] for i in c.get("/study/assessment").json()["items"]} == {"C"}
    assert _take_test(c, 4)["stage"] == "done"


def test_pretest_band_balances_arms(client, make_client, test_db):
    exp_id = _experiment(client, {**STUDY, "study": {"learning_minutes": 0}})
    for score in (1, 1, ASSESSMENT_MAX - 1, ASSESSMENT_MAX - 1):
        c = make_client("student")
        _take_test(c, score)
        assert c.post("/sessions", json={"session_id": f"s-{c.user.id}"}).status_code == 200
    rows = test_db.query(models.ExperimentAssignment).filter_by(experiment_id=exp_id).all()
    by_stratum: dict[str, set] = {}
    for r in rows:
        by_stratum.setdefault(r.stratum, set()).add(r.variant)
    # Within each band, one learner per arm.
    assert by_stratum == {"pretest_low": {"control", "adaptive"}, "pretest_high": {"control", "adaptive"}}


def test_invalid_study_configs_are_refused(client):
    for study_cfg in ({"learning_minutes": -1}, {"retention_days": 0}, {"surveys": []}):
        r = client.post("/experiments", json={"name": "x", "config": {**STUDY, "study": study_cfg}})
        assert r.status_code == 422


def test_study_steps_are_exported_and_deleted(client, student_client, test_db):
    _experiment(client)
    _take_test(student_client, 3)
    exported = student_client.get("/me/data").json()
    assert [s["step"] for s in exported["study_steps"]] == ["pretest"]
    assert student_client.delete("/me/data").status_code == 200
    assert test_db.query(models.StudyStep).count() == 0


def test_stratum_without_a_study_is_unchanged(client, student_client, test_db):
    client.post("/experiments", json={"name": "plain", "config": {"variants": {"a": {}, "b": {}}}})
    assert student_client.post("/sessions", json={"session_id": "p"}).status_code == 200
    assert test_db.query(models.ExperimentAssignment).one().stratum == experiments.NO_PRETEST


def test_tlx_scoring_and_validation(client, student_client):
    from app.study_instruments import tlx_score
    assert tlx_score(TLX) == 45.0
    _experiment(client, {**STUDY, "study": {"learning_minutes": 0}})
    c = student_client
    _take_test(c, 3)
    assert c.post("/study/tlx", json={"answers": TLX}).status_code == 409  # not yet: learning first
    c.post("/study/learning/finish")
    for bad in ({**TLX, "mental": 101}, {**TLX, "mental": 33}, {k: v for k, v in TLX.items() if k != "effort"},
                {**TLX, "fun": 5}):
        assert c.post("/study/tlx", json={"answers": bad}).status_code == 422
    assert c.get("/study/tlx").json()["items"][3]["low"] == "Perfect"
    assert c.post("/study/tlx", json={"answers": TLX}).json()["stage"] == "posttest"


def test_participants_csv_is_de_identified_with_item_scores(client, student_client, clock, test_db):
    import csv
    import io
    exp_id = _experiment(client)
    c = student_client
    _take_test(c, correct=2)
    assert c.post("/sessions", json={"session_id": "csv-learn"}).status_code == 200  # assigned here
    clock.ms += 10 * MIN
    c.post("/study/learning/finish")
    c.post("/study/tlx", json={"answers": TLX})
    _take_test(c, correct=5)
    c.post("/study/sus", json={"answers": [4, 2] * 5})

    r = client.get(f"/experiments/{exp_id}/participants.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert c.user.id not in r.text and "@" not in r.text
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 1 and list(rows[0]) == study.PARTICIPANT_COLUMNS
    row = rows[0]
    assert row["participant"] == study.pseudonym(exp_id, c.user.id)
    assert float(row["pretest_score"]) == round(2 / ASSESSMENT_MAX, 4)
    assert float(row["posttest_score"]) == round(5 / ASSESSMENT_MAX, 4)
    assert float(row["normalized_gain"]) == round(normalized_change(2, 5, ASSESSMENT_MAX), 4)
    assert float(row["sus"]) == 75.0
    assert [row[f"pretest_q{i}"] for i in range(1, 7)] == ["1", "1", "0", "0", "0", "0"]
    assert row["retention_q1"] == "" and float(row["learning_minutes"]) == 10.0
    assert student_client.get(f"/experiments/{exp_id}/participants.csv").status_code == 403
    assert client.get("/experiments/nope/participants.csv").status_code == 404


def test_paas_labels_match_the_frontend():
    import re
    from pathlib import Path

    from app.study_instruments import PAAS_LABELS
    ts = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "experienceSampling.ts").read_text()
    block = ts[ts.index("PAAS_LABELS = ["):ts.index("] as const")]
    assert re.findall(r'"([^"]+)"', block) == PAAS_LABELS


def test_printable_instruments_hide_the_key_unless_asked():
    from app.study_instruments import printable

    plain, keyed = printable(), printable(answers=True)
    assert "*Answer:" not in plain and keyed.count("*Answer:") == 3 * ASSESSMENT_MAX
    for item in (i for form in ASSESSMENT_FORMS.values() for i in form):
        assert item["code"] in plain
    assert "Strongly disagree" in plain and "Mental demand" in plain and "Very, very high mental effort" in plain


def test_paas_questions_match_the_frontend():
    from pathlib import Path

    from app.study_instruments import PAAS_QUESTIONS
    tsx = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "EffortProbe.tsx").read_text()
    for question in PAAS_QUESTIONS.values():
        assert f'"{question}"' in tsx


def test_the_committed_instruments_file_is_up_to_date():
    from pathlib import Path

    from app.study_instruments import printable
    committed = (Path(__file__).resolve().parents[2] / "docs" / "study" / "irb" / "instruments.md").read_text()
    # Regenerate with: cd backend && python -m app.cli instruments --out ../docs/study/irb/instruments.md
    assert committed == printable()
