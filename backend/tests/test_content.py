"""The content bank (app/content.py): schema, skill graph, hidden tests."""

import shutil
from pathlib import Path

import pytest
import yaml

from app.content import ContentError, load
from app.problems import BANK_VERSION, PROBLEM_BANK, SKILLS, get_problem
from app.sequencer import grade

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")


def test_bank_is_large_and_covers_every_skill_and_level():
    assert len(PROBLEM_BANK) >= 100
    assert {p["skills"][0] for p in PROBLEM_BANK} == set(SKILLS)
    assert {p["difficulty"] for p in PROBLEM_BANK} == {1, 2, 3, 4, 5}
    for p in PROBLEM_BANK:
        assert len(p["hidden_tests"]) >= 2, p["id"]
        assert "SUBGOAL:" in p["reference_solution"], p["id"]
        assert p["prerequisites"] is not None
    assert len(BANK_VERSION) == 12


def test_prerequisites_default_to_the_main_skills():
    assert get_problem("sum_two")["prerequisites"] == []
    assert get_problem("min_coins")["prerequisites"] == ["recursion", "arrays"]


def test_api_never_sends_hidden_tests_or_solutions(client):
    p = client.get("/problems/sum_two").json()
    assert "hidden_tests" not in p and "reference_solution" not in p
    assert len(p["test_cases"]) == 3


@needs_node
def test_hidden_failures_do_not_reveal_the_test():
    # Hard-codes the visible examples: passes them, fails the hidden tests.
    code = ("function sum(a, b) { const k = a + ',' + b;"
            " return {'1,2': 3, '-1,5': 4, '0,0': 0}[k]; }")
    r = grade(get_problem("sum_two"), code)
    assert not r["correct"] and r["error_kind"] == "wrong"
    assert (r["tests_passed"], r["hidden_passed"], r["hidden_total"]) == (3, 0, 3)
    assert all(e.startswith("Hidden test") for e in r["errors"][:-1])
    assert "passes the examples" in r["errors"][-1]
    assert "100" not in " ".join(r["errors"]) and "60" not in " ".join(r["errors"])


def _bank(tmp_path: Path, skills: list, items: list) -> Path:
    (tmp_path / "problems").mkdir(parents=True)
    (tmp_path / "skills.yaml").write_text(yaml.safe_dump(skills))
    (tmp_path / "problems" / "u.yaml").write_text(yaml.safe_dump(items))
    return tmp_path


def _item(**kw):
    base = {"id": "x", "version": 1, "title": "X", "description": "d", "difficulty": 1, "skills": ["a"],
            "function_name": "f", "starter_code": "function f() {}",
            "test_cases": [{"input": [1], "expected": 1}, {"input": [2], "expected": 2}],
            "hidden_tests": [{"input": [3], "expected": 3}, {"input": [4], "expected": 4}],
            "reference_solution": "function f(x) { return x; }"}
    return {**base, **kw}


def test_loader_rejects_broken_content(tmp_path):
    ok = [{"id": "a", "title": "A"}]
    assert len(load(_bank(tmp_path / "ok", ok, [_item()]))[1]) == 1
    with pytest.raises(ContentError, match="cycle"):
        load(_bank(tmp_path / "cyc", [{"id": "a", "title": "A", "prerequisites": ["b"]},
                                      {"id": "b", "title": "B", "prerequisites": ["a"]}], [_item()]))
    with pytest.raises(ContentError, match="unknown skill"):
        load(_bank(tmp_path / "sk", ok, [_item(skills=["nope"])]))
    with pytest.raises(ContentError, match="duplicate"):
        load(_bank(tmp_path / "dup", ok, [_item(), _item()]))
    with pytest.raises(ContentError, match="no expected"):
        load(_bank(tmp_path / "exp", ok, [_item(hidden_tests=[{"input": [3]}, {"input": [4]}])]))
    with pytest.raises(ContentError):
        load(_bank(tmp_path / "few", ok, [_item(hidden_tests=[{"input": [3], "expected": 3}])]))


def test_fill_expected_check_passes():
    import subprocess
    import sys
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, str(root / "scripts" / "fill_expected.py"), "--check"],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


@needs_node
def test_submission_records_item_version_and_hidden_counts(client, test_db):
    from app import models
    client.post("/sessions", json={"session_id": "cv-s", "consent_telemetry": True, "consent_webcam": False})
    r = client.post("/problems/submit", json={"session_id": "cv-s", "problem_id": "sum_two",
                                              "code": "function sum(a, b) { return a + b; }"}).json()
    assert r["correct"] and r["hidden_total"] == r["hidden_passed"] == 3
    sub = test_db.query(models.Submission).filter_by(session_id="cv-s").one()
    assert (sub.problem_version, sub.hidden_passed, sub.hidden_total) == (get_problem("sum_two")["version"], 3, 3)
