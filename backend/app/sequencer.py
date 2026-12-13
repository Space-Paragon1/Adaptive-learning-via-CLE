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

from .execution import execute_js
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
) -> dict | None:
    """Pick the unsolved problem closest to the target difficulty.

    Deterministic: ties are broken by preferring the easier side when load is
    HIGH and the harder side otherwise, then by bank order. Both
    ``POST /problems/submit`` and ``GET /problems/next`` call this with the
    same inputs, so they agree on what comes next.
    """
    unsolved = [p for p in PROBLEM_BANK if p["id"] not in solved_ids and p["id"] != exclude_id]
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


def build_script(problem: dict, code: str, marker: str) -> str:
    entry = problem["function_name"]
    if not _IDENTIFIER.match(entry):
        raise ValueError(f"invalid function_name {entry!r}")
    kind = "stack" if problem.get("grader") == "stack" else "function"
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
    """Run every test case of ``problem`` against ``code`` in one sandboxed process."""
    test_cases = problem["test_cases"]
    total = len(test_cases)

    def fail(msg: str, kind: str) -> dict:
        return {"correct": False, "tests_passed": 0, "tests_total": total, "errors": [msg], "error_kind": kind}

    marker = f"__ALT_RESULT_{secrets.token_hex(8)}__"
    res = execute_js(build_script(problem, code, marker), timeout=timeout)

    if res.infra_error:
        return fail(res.infra_error, "infra")
    if res.timed_out:
        return fail("Timeout: code took too long to execute (possible infinite loop)", "timeout")
    if marker not in res.stdout:
        line = _first_error_line(res.stderr) or "Program exited without producing results"
        return fail(line, "compile" if line.startswith("SyntaxError") else "runtime")

    try:
        results = json.loads(res.stdout.split(marker, 1)[1])
    except (json.JSONDecodeError, IndexError):
        return fail("Could not read grader output", "infra")

    passed = 0
    errors: list[str] = []
    threw = False
    for i, (tc, r) in enumerate(zip(test_cases, results, strict=False)):
        if r.get("pass"):
            passed += 1
        elif "error" in r:
            threw = True
            errors.append(f"Test {i + 1}: {r['error']}")
        else:
            errors.append(f"Test {i + 1}: expected {json.dumps(tc['expected'])}, got {r.get('got')}")

    correct = passed == total
    kind = None if correct else ("runtime" if threw else "wrong")
    return {"correct": correct, "tests_passed": passed, "tests_total": total, "errors": errors, "error_kind": kind}


def _first_error_line(stderr: str) -> str:
    """Pull the useful line (e.g. 'SyntaxError: Unexpected token') out of a Node trace."""
    for line in stderr.splitlines():
        stripped = line.strip()
        head = stripped.split(":")[0]
        if stripped and (head.endswith("Error") or head == "Error"):
            return stripped[:300]
    return stderr.strip()[:300]
