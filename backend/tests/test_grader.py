"""Every problem in the bank must be gradable.

Runs each problem's reference solution through the real grader. This is the
test that would have caught problems whose function name the grader could not
resolve, and test cases whose expected output was wrong.
"""

import shutil

import pytest

from app.problems import PROBLEM_BANK
from app.reference_solutions import REFERENCE_SOLUTIONS
from app.sequencer import grade, select_next_problem, target_difficulty

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")


def test_every_problem_has_metadata_and_reference():
    ids = [p["id"] for p in PROBLEM_BANK]
    assert len(ids) == len(set(ids)), "duplicate problem ids"
    for p in PROBLEM_BANK:
        assert p.get("function_name"), f"{p['id']} has no function_name"
        assert p["function_name"] in p["starter_code"], f"{p['id']}: starter code doesn't define {p['function_name']}"
        assert p["id"] in REFERENCE_SOLUTIONS, f"{p['id']} has no reference solution"
        assert 1 <= p["difficulty"] <= 5
        assert p["test_cases"], f"{p['id']} has no test cases"
    assert set(REFERENCE_SOLUTIONS) == set(ids), "reference solutions for unknown problems"


@needs_node
@pytest.mark.parametrize("problem", PROBLEM_BANK, ids=lambda p: p["id"])
def test_reference_solution_passes(problem):
    result = grade(problem, REFERENCE_SOLUTIONS[problem["id"]])
    assert result["correct"], result["errors"]
    assert result["tests_passed"] == result["tests_total"] == len(problem["test_cases"]) + len(problem["hidden_tests"])
    assert result["hidden_passed"] == result["hidden_total"] == len(problem["hidden_tests"])


@needs_node
@pytest.mark.parametrize("problem", PROBLEM_BANK, ids=lambda p: p["id"])
def test_starter_code_does_not_pass(problem):
    assert not grade(problem, problem["starter_code"])["correct"]


SUM = next(p for p in PROBLEM_BANK if p["id"] == "sum_two")


@needs_node
def test_syntax_error_is_reported():
    r = grade(SUM, "function sum(a, b) { return a + b")
    assert not r["correct"]
    assert "SyntaxError" in r["errors"][0]
    assert r["error_kind"] == "compile"


@needs_node
def test_infinite_loop_times_out():
    r = grade(SUM, "function sum(a, b) { while (true) {} }", timeout=2)
    assert not r["correct"]
    assert "Timeout" in r["errors"][0]
    assert r["error_kind"] == "timeout"


@needs_node
def test_partial_credit_and_console_output():
    r = grade(SUM, "function sum(a, b) { console.log('debug'); return a - b; }")
    assert r["tests_passed"] == 1  # 0 - 0 == 0
    assert r["tests_total"] == 6  # 3 visible + 3 hidden
    assert "expected 3" in r["errors"][0]
    assert r["error_kind"] == "wrong"


@needs_node
def test_runtime_error_per_test():
    r = grade(SUM, "function sum(a, b) { if (a < 0) throw new Error('neg'); return a + b; }")
    assert r["tests_passed"] == 4  # 2 visible + 2 hidden have a >= 0
    assert any("neg" in e for e in r["errors"])
    assert r["error_kind"] == "runtime"


@needs_node
def test_missing_function_is_runtime_error():
    r = grade(SUM, "function add(a, b) { return a + b; }")
    assert r["error_kind"] == "runtime"
    assert "sum is not defined" in r["errors"][0]


@needs_node
def test_top_level_throw_is_runtime_error():
    r = grade(SUM, "throw new TypeError('boom'); function sum(a, b) { return a + b; }")
    assert r["error_kind"] == "runtime"
    assert r["errors"][0].startswith("TypeError: boom")


@needs_node
def test_correct_has_no_error_kind():
    assert grade(SUM, "const sum = (a, b) => a + b;")["error_kind"] is None


def test_build_script_rejects_bad_entry_name():
    bad = {**SUM, "function_name": "sum; process.exit()"}
    with pytest.raises(ValueError):
        from app.sequencer import build_script
        build_script(bad, "", "m")


@needs_node
def test_harness_output_cannot_be_forged():
    # A learner can't print a fake "all passed" payload: the marker is random per run.
    r = grade(SUM, 'process.stdout.write("__ALT_RESULT__[{\\"pass\\":true}]"); function sum() { return 0; }')
    assert not r["correct"]


# --- sequencing ------------------------------------------------------------

def test_target_difficulty_moves_one_step():
    assert target_difficulty(1, "LOW") == 2
    assert target_difficulty(3, "HIGH") == 2
    assert target_difficulty(3, "MED") == 3
    assert target_difficulty(None, None) == 1
    assert target_difficulty(None, "LOW") == 1  # no history -> start easy
    assert target_difficulty(5, "LOW") == 5
    assert target_difficulty(1, "HIGH") == 1


def test_low_load_never_jumps_to_hardest():
    nxt = select_next_problem({"sum_two"}, "LOW", current_difficulty=1)
    assert nxt["difficulty"] == 2


def test_high_load_steps_down():
    nxt = select_next_problem(set(), "HIGH", current_difficulty=4)
    assert nxt["difficulty"] == 3


def test_selection_is_deterministic():
    a = select_next_problem({"sum_two"}, "MED", current_difficulty=2)
    b = select_next_problem({"sum_two"}, "MED", current_difficulty=2)
    assert a["id"] == b["id"]


def test_falls_back_to_nearest_level_when_level_exhausted():
    solved = {p["id"] for p in PROBLEM_BANK if p["difficulty"] == 2}
    nxt = select_next_problem(solved, "MED", current_difficulty=2)
    assert nxt["difficulty"] == 3  # MED/LOW prefers the harder side on ties


def test_returns_none_when_all_solved():
    assert select_next_problem({p["id"] for p in PROBLEM_BANK}, None) is None
