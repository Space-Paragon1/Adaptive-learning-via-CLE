"""Problem sequencing and submission grading.

Grading never runs learner code in this process: ``app.execution`` sends it to
the sandboxed runner service (or, in development, a local node child process).
The test harness is shared with the runner: ``runner/harness.js``.
"""

from __future__ import annotations

import json
import re
import secrets
from functools import lru_cache

from .execution import execute, runner_file
from .problems import PROBLEM_BANK, get_problem
from .settings import settings

MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 5


# ---------------------------------------------------------------------------
# Sequencing
# ---------------------------------------------------------------------------

def target_difficulty(current_difficulty: int | None, load_label: str | None) -> int:
    """Map the learner's current level and load estimate to a target difficulty.

    HIGH load steps down one level, LOW load steps up one level, anything else
    stays at the current level. The step is always one level so the learner is
    never thrown from "sum two numbers" straight to the hardest item.
    """
    if current_difficulty is None:
        # No history yet: an empty telemetry window is not evidence of low load.
        return MIN_DIFFICULTY
    level = current_difficulty
    if load_label == "HIGH":
        level -= 1
    elif load_label == "LOW":
        level += 1
    return max(MIN_DIFFICULTY, min(MAX_DIFFICULTY, level))


def select_next_problem(
    solved_ids: set[str],
    current_load: str | None,
    current_difficulty: int | None = None,
    exclude_id: str | None = None,
    language: str = "javascript",
) -> dict | None:
    """Pick the unsolved problem closest to the target difficulty.

    Deterministic: ties are broken by preferring the easier side when load is
    HIGH and the harder side otherwise, then by bank order. Both
    ``POST /problems/submit`` and ``GET /problems/next`` call this with the
    same inputs, so they agree on what comes next. Only items in ``language`` are
    considered: a learner practising JavaScript is never switched to Python.
    """
    unsolved = [p for p in PROBLEM_BANK if p["id"] not in solved_ids and p["id"] != exclude_id
                and p.get("language", "javascript") == language]
    if not unsolved:
        return None

    target = target_difficulty(current_difficulty, current_load)
    prefer_easier = current_load == "HIGH"

    def rank(item: tuple[int, dict]) -> tuple[int, int, int]:
        idx, p = item
        dist = abs(p["difficulty"] - target)
        below = p["difficulty"] < target
        side = 0 if below == prefer_easier else 1
        if dist == 0:
            side = 0
        return dist, side, idx

    return min(enumerate(unsolved), key=rank)[1]


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------

_IDENTIFIER = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")

# error_kind values reported to the client (and logged as telemetry events):
#   "compile"  the code didn't parse
#   "runtime"  it threw (at load time or in at least one test)
#   "timeout"  it ran too long
#   "wrong"    it ran but gave wrong answers
#   "infra"    the grader itself failed; not the learner's fault
#   None       all tests passed


@lru_cache(maxsize=1)
def _harness_template() -> str:
    return settings.HARNESS_PATH.read_text()


@lru_cache(maxsize=1)
def _py_harness_template() -> str:
    return runner_file("harness.py").read_text()


_PY_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def build_script(problem: dict, code: str, marker: str) -> str:
    entry = problem["function_name"]
    kind = "function" if problem.get("grader", "function") == "function" else "class"
    if problem.get("language", "javascript") == "python":
        if not _PY_IDENTIFIER.match(entry):
            raise ValueError(f"invalid function_name {entry!r}")
        # Python string literals (repr), decoded by the harness: JSON's true/null aren't Python.
        harness = (
            _py_harness_template()
            .replace("__ALT_TESTS__", repr(json.dumps(problem["test_cases"])))
            .replace("__ALT_MARKER__", repr(marker))
            .replace("__ALT_KIND__", repr(kind))
            .replace("__ALT_ENTRY__", repr(entry))
        )
        return f"{code}\n\n{harness}"
    if not _IDENTIFIER.match(entry):
        raise ValueError(f"invalid function_name {entry!r}")
    harness = (
        _harness_template()
        .replace("__ALT_TESTS__", json.dumps(problem["test_cases"]))
        .replace("__ALT_MARKER__", json.dumps(marker))
        .replace("__ALT_KIND__", json.dumps(kind))
        .replace("__ALT_ENTRY_REF__", f'(typeof {entry} !== "undefined" ? {entry} : undefined)')
        .replace("__ALT_ENTRY__", json.dumps(entry))
    )
    return f"{code}\n{harness}"


def evaluate_submission(problem_id: str, code: str) -> dict:
    problem = get_problem(problem_id)
    if not problem:
        return {"correct": False, "tests_passed": 0, "tests_total": 0,
                "errors": ["Problem not found"], "error_kind": "infra"}
    return grade(problem, code)


def grade(problem: dict, code: str, timeout: float = 5.0) -> dict:
    """Run every test of ``problem``, visible then hidden, against ``code`` in one sandboxed process.

    Hidden tests (content files' ``hidden_tests``) count toward correctness, but
    their inputs and expected values are never reported: a failure only says
    which hidden test failed and, if the code threw, the error type.
    """
    visible = problem["test_cases"]
    hidden = problem.get("hidden_tests", [])
    tests = [*visible, *hidden]
    total = len(tests)

    def fail(msg: str, kind: str) -> dict:
        return {"correct": False, "tests_passed": 0, "tests_total": total, "hidden_passed": 0,
                "hidden_total": len(hidden), "errors": [msg], "error_kind": kind}

    marker = f"__ALT_RESULT_{secrets.token_hex(8)}__"
    language = problem.get("language", "javascript")
    res = execute(build_script({**problem, "test_cases": tests}, code, marker), language, timeout=timeout)

    if res.infra_error:
        return fail(res.infra_error, "infra")
    if res.timed_out:
        return fail("Timeout: code took too long to execute (possible infinite loop)", "timeout")
    if marker not in res.stdout:
        line = _first_error_line(res.stderr, language) or "Program exited without producing results"
        return fail(line, "compile" if line.startswith(_COMPILE_ERRORS) else "runtime")

    try:
        results = json.loads(res.stdout.split(marker, 1)[1])
    except (json.JSONDecodeError, IndexError):
        return fail("Could not read grader output", "infra")

    passed = hidden_passed = 0
    errors: list[str] = []
    threw = False
    for i, (tc, r) in enumerate(zip(tests, results, strict=False)):
        is_hidden = i >= len(visible)
        if r.get("pass"):
            passed += 1
            hidden_passed += is_hidden
            continue
        threw = threw or "error" in r
        if is_hidden:
            n = i - len(visible) + 1
            why = f"threw {r.get('error_name', 'an error')}" if "error" in r else "gave a wrong answer"
            errors.append(f"Hidden test {n}: {why}.")
        elif "error" in r:
            errors.append(f"Test {i + 1}: {r['error']}")
        else:
            errors.append(f"Test {i + 1}: expected {json.dumps(tc['expected'])}, got {r.get('got')}")
    visible_passed = passed - hidden_passed
    if visible_passed == len(visible) and hidden_passed < len(hidden):
        errors.append("Your code passes the examples but not every case: check edge cases.")

    correct = passed == total
    kind = None if correct else ("runtime" if threw else "wrong")
    return {"correct": correct, "tests_passed": passed, "tests_total": total, "hidden_passed": hidden_passed,
            "hidden_total": len(hidden), "errors": errors, "error_kind": kind}


_COMPILE_ERRORS = ("SyntaxError", "IndentationError", "TabError")


def _first_error_line(stderr: str, language: str = "javascript") -> str:
    """Pull the useful line (e.g. 'SyntaxError: Unexpected token') out of a Node or Python trace.

    Node puts it near the top; Python's traceback ends with it.
    """
    lines = stderr.splitlines()
    if language == "python":
        lines = [ln for ln in reversed(lines) if ln and not ln.startswith(" ")]
    for line in lines:
        stripped = line.strip()
        head = stripped.split(":")[0]
        if stripped and (head.endswith("Error") or head == "Error"):
            return stripped[:300]
    return stderr.strip()[:300]
