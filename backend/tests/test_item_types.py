"""Item types derived from SUBGOAL-annotated reference solutions (app/item_types.py)."""

import shutil
import subprocess

import pytest

from app import item_types as it
from app import models
from app.problems import PROBLEM_BANK, get_problem
from app.sequencer import grade

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")

SEARCH = get_problem("binary_search")["reference_solution"]


def test_steps_stop_at_a_closing_scope_and_keep_brackets_balanced():
    lines, steps = it.steps(SEARCH)
    assert [s.label for s in steps] == ["Search the whole array at first", "Look at the middle element",
                                        "Keep the half that can still hold the target", "Not found"]
    # The first step may not take the `while (...) {` its closing brace lives elsewhere.
    first = steps[0].blank
    assert first is not None
    assert [lines[i].strip() for i in range(*first)] == ["let lo = 0;", "let hi = arr.length - 1;"]


def test_faded_blanks_from_the_end_and_completion_blanks_the_core():
    one = it.faded(SEARCH, 1)
    assert "// TODO: Not found" in one and "return -1" not in one and "return mid;" in one
    all_ = it.faded(SEARCH, 99)  # clamped
    assert all_.count("// TODO:") == 4 and "SUBGOAL" not in all_
    core = it.completion(SEARCH)
    assert core.count("// TODO:") == 1 and "// TODO: Keep the half" in core


def test_every_item_yields_parseable_faded_and_completion_code():
    if shutil.which("node") is None:
        pytest.skip("Node.js not available")
    script = "for (const s of JSON.parse(require('fs').readFileSync(0,'utf8'))) new Function(s)"
    variants = []
    for p in PROBLEM_BANK:
        sol = p["reference_solution"]
        n = len(it.blankable(sol))
        assert n >= 1, p["id"]
        mine = [it.faded(sol, k) for k in range(1, n + 1)] + [it.completion(sol)]
        if p.get("language") == "python":
            for code in mine:  # Python: compile() parses without running
                assert "pass  # TODO:" in code, (p["id"], code)
                compile(code, p["id"], "exec")
        else:
            variants += mine
    import json
    r = subprocess.run([shutil.which("node"), "-e", script], input=json.dumps(variants),
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr


@needs_node
def test_parsons_lines_in_the_right_order_pass_and_ids_hide_the_order():
    p = get_problem("binary_search")
    lines = it.parsons_lines(p["reference_solution"], "seed")
    original = [line.strip() for line in p["reference_solution"].strip().split("\n")
                if line.strip() and "SUBGOAL" not in line]
    assert [x["text"] for x in lines] != original
    assert sorted(x["text"] for x in lines) == sorted(original)
    assert [x["text"] for x in sorted(lines, key=lambda x: x["id"])] != original
    # Rebuild in the solution's order: it is correct.
    pool = list(lines)
    ordered = []
    for text in original:
        hit = next(x for x in pool if x["text"] == text)
        pool.remove(hit)
        ordered.append(" " * hit["indent"] + hit["text"])
    assert grade(p, "\n".join(ordered))["correct"]
    assert it.parsons_lines(p["reference_solution"], "seed") == lines  # deterministic per seed


def test_item_view_endpoint_logs_each_presentation(client, test_db):
    client.post("/sessions", json={"session_id": "it-s", "consent_telemetry": True, "consent_webcam": False})
    worked = client.get("/problems/binary_search/as/worked", params={"session_id": "it-s"}).json()
    assert "SUBGOAL" in worked["code"] and worked["support"] == 1.0
    assert [s["label"] for s in worked["steps"]][-1] == "Not found"
    faded = client.get("/problems/binary_search/as/faded", params={"session_id": "it-s", "level": 2}).json()
    assert faded["level"] == 2 and faded["max_level"] == 4 and faded["starter_code"].count("TODO") == 2
    parsons = client.get("/problems/sum_two/as/parsons", params={"session_id": "it-s"}).json()
    assert len(parsons["lines"]) == 3 and parsons["code"] is None
    full = client.get("/problems/sum_two/as/full", params={"session_id": "it-s"}).json()
    assert full["starter_code"] == get_problem("sum_two")["starter_code"]
    rows = test_db.query(models.ItemPresentation).filter_by(session_id="it-s").order_by(models.ItemPresentation.id)
    assert [(r.item_type, r.level) for r in rows] == [("worked", None), ("faded", 2), ("parsons", None),
                                                     ("full", None)]
    assert client.get("/problems/sum_two/as/nope", params={"session_id": "it-s"}).status_code == 404
    assert client.get("/problems/nope/as/worked", params={"session_id": "it-s"}).status_code == 404


def test_item_view_needs_an_owned_session(client, student_client):
    client.post("/sessions", json={"session_id": "mine", "consent_telemetry": True, "consent_webcam": False})
    assert student_client.get("/problems/sum_two/as/worked", params={"session_id": "mine"}).status_code == 404


@needs_node
def test_submission_records_its_item_type(client, test_db):
    client.post("/sessions", json={"session_id": "it-sub", "consent_telemetry": True, "consent_webcam": False})
    r = client.post("/problems/submit", json={"session_id": "it-sub", "problem_id": "sum_two", "item_type": "parsons",
                                              "code": "function sum(a, b) {\n  return a + b;\n}"})
    assert r.json()["correct"]
    assert test_db.query(models.Submission).filter_by(session_id="it-sub").one().item_type == "parsons"
    bad = client.post("/problems/submit", json={"session_id": "it-sub", "problem_id": "sum_two",
                                                "item_type": "worked", "code": "x"})
    assert bad.status_code == 422  # worked examples are studied, not submitted
