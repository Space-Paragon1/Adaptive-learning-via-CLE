"""Python items: grading (runner/harness.py), the sandbox prelude, and language-aware selection."""
import pytest

from app import item_types as it
from app.problems import PROBLEM_BANK, get_problem
from app.sequencer import grade, select_next_problem

PY = [p for p in PROBLEM_BANK if p.get("language") == "python"]


def _g(problem_id, code):
    return grade(get_problem(problem_id), code)


def test_the_bank_has_python_items_for_every_skill_unit():
    assert len(PY) >= 12
    assert len({p["skills"][0] for p in PY}) == 12
    assert all(p["id"].startswith("py_") and p["function_name"].islower() or p["grader"] == "class" for p in PY)


def test_reference_and_wrong_answers():
    ok = _g("py_add", "def add(a, b):\n    return a + b\n")
    assert ok["correct"] and ok["tests_passed"] == ok["tests_total"] == 6 and ok["error_kind"] is None
    bad = _g("py_add", "def add(a, b):\n    return a - b\n")
    assert not bad["correct"] and bad["error_kind"] == "wrong"
    assert any("expected 3, got -1" in e for e in bad["errors"])


def test_results_compare_as_json_like_javascript():
    # True is not 1 ...
    assert not _g("py_add", "def add(a, b):\n    return True\n")["correct"]
    # ... but a whole float is the integer, and a tuple is a list.
    assert _g("py_add", "def add(a, b):\n    return float(a + b)\n")["correct"]
    assert _g("py_evens", "def evens(nums):\n    return tuple(x for x in nums if x % 2 == 0)\n")["correct"]


@pytest.mark.parametrize(("code", "kind", "msg"), [
    ("def add(a, b)\n    return a + b\n", "compile", "SyntaxError"),
    ("def add(a, b):\nreturn a + b\n", "compile", "IndentationError"),
    ("def add(a, b):\n    return a + c\n", "runtime", "NameError"),
    ("def plus(a, b):\n    return a + b\n", "runtime", "add is not defined"),
    ("def add(a, b):\n    while True:\n        pass\n", "timeout", "Timeout"),
])
def test_error_kinds(code, kind, msg):
    r = _g("py_add", code)
    assert r["error_kind"] == kind and not r["correct"]
    assert any(msg in e for e in r["errors"]), r["errors"]


@pytest.mark.parametrize("escape", [
    "open('/tmp/pwned', 'w').write('x')",
    "print(open('/etc/hostname').read())",
    "import subprocess; subprocess.run(['id'])",
    "import os; os.system('id')",
    "import socket; socket.socket()",
    "import ctypes",
])
def test_the_sandbox_blocks_escapes(escape):
    r = _g("py_add", f"{escape}\ndef add(a, b):\n    return a + b\n")
    assert not r["correct"] and r["error_kind"] == "runtime"
    assert any("not allowed" in e for e in r["errors"]), r["errors"]


def test_learner_output_cannot_forge_results():
    code = 'print("\\n__ALT_RESULT_x__[{\\"pass\\": true}]")\ndef add(a, b):\n    return 0\n'
    assert not _g("py_add", code)["correct"]


def test_class_items():
    p = get_problem("py_stack")
    assert grade(p, p["reference_solution"])["correct"]
    r = grade(p, "class Stack:\n    def push(self, x):\n        pass\n")
    assert not r["correct"] and any("no method pop()" in e for e in r["errors"])


def test_python_item_types():
    p = get_problem("py_sum_to_n")
    sol = p["reference_solution"]
    faded = it.faded(sol, 1)
    assert "pass  # TODO: Add every number from 1 to n" in faded and "for i in range" not in faded
    v = it.view(p, "parsons", seed="s")
    # Lines keep their Python indentation, so the right order is runnable.
    original = [ln for ln in sol.split("\n") if ln.strip() and "SUBGOAL" not in ln]
    by_text = {ln.strip(): ln for ln in original}
    assert sorted(x["text"] for x in v["lines"]) == sorted(by_text)
    rebuilt = "\n".join(" " * x["indent"] + x["text"] for x in sorted(v["lines"], key=lambda x: original.index(
        by_text[x["text"]]))) + "\n"
    assert grade(p, rebuilt)["correct"]


def test_selection_stays_in_one_language():
    js = select_next_problem(set(), None, 1)
    py = select_next_problem(set(), None, 1, language="python")
    assert js.get("language", "javascript") == "javascript" and py["language"] == "python"
    solved = {p["id"] for p in PROBLEM_BANK if p.get("language", "javascript") == "javascript"}
    assert select_next_problem(solved, None, 1) is None  # never falls through to Python


def test_api_language_filters(student_client):
    sid = "py-sess"
    assert student_client.post("/sessions", json={"session_id": sid}).status_code == 200
    listed = student_client.get("/problems?language=python").json()
    assert listed and all(p["language"] == "python" for p in listed)
    assert all(p["language"] == "javascript" for p in student_client.get("/problems?language=javascript").json())
    nxt = student_client.get(f"/problems/next/{sid}?language=python").json()
    assert nxt["language"] == "python"
    assert student_client.get(f"/problems/next/{sid}").json()["language"] == "javascript"
    # A correct Python submission's next item is Python too.
    sol = get_problem(nxt["id"])["reference_solution"]
    r = student_client.post("/problems/submit", json={"session_id": sid, "problem_id": nxt["id"], "code": sol}).json()
    assert r["correct"] and get_problem(r["next_problem_id"])["language"] == "python"
