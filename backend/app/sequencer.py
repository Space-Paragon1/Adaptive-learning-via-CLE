"""Problem sequencing and submission grading.

Grading runs the learner's code in a separate Node.js process. This is a
stop-gap until the sandboxed runner from roadmap Phase 1 lands: when the local
Node supports it, the process is started with Node's permission model, which
blocks file writes, child processes and worker threads. It does NOT block
network access and is not a security boundary. Never expose this grader to
untrusted users without the Phase 1 sandbox.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import tempfile
from functools import lru_cache

from .problems import PROBLEM_BANK, get_problem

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

_HARNESS = r"""
;(function (__tests, __marker, __grader) {
  var __results = [];
  var __fn;
  try {
    __fn = __grader.kind === "stack" ? null : eval(__grader.entry);
  } catch (e) {
    __fn = undefined;
  }
  for (var __i = 0; __i < __tests.length; __i++) {
    var __tc = __tests[__i];
    try {
      var __got;
      if (__grader.kind === "stack") {
        var __Cls = eval(__grader.entry);
        var __s = new __Cls();
        __got = [];
        for (var __j = 0; __j < __tc.input.length; __j++) {
          var __cmd = __tc.input[__j];
          if (__cmd.indexOf("push:") === 0) __got.push(__s.push(JSON.parse(__cmd.slice(5))));
          else if (__cmd === "pop") __got.push(__s.pop());
          else if (__cmd === "peek") __got.push(__s.peek());
        }
      } else {
        if (typeof __fn !== "function") {
          throw new ReferenceError(__grader.entry + " is not defined as a function");
        }
        __got = __fn.apply(null, JSON.parse(JSON.stringify(__tc.input)));
      }
      var __gotJson = JSON.stringify(__got === undefined ? null : __got);
      var __expJson = JSON.stringify(__tc.expected);
      __results.push({ pass: __gotJson === __expJson, got: __gotJson === undefined ? "undefined" : __gotJson });
    } catch (e) {
      __results.push({ pass: false, error: (e && e.name ? e.name + ": " : "") + (e && e.message ? e.message : String(e)) });
    }
  }
  process.stdout.write("\n" + __marker + JSON.stringify(__results));
})(__ALT_TESTS__, __ALT_MARKER__, __ALT_GRADER__);
"""


def evaluate_submission(problem_id: str, code: str) -> dict:
    problem = get_problem(problem_id)
    if not problem:
        return {"correct": False, "tests_passed": 0, "tests_total": 0, "errors": ["Problem not found"]}
    return grade(problem, code)


def grade(problem: dict, code: str, timeout: float = 5.0) -> dict:
    """Run every test case of ``problem`` against ``code`` in one Node process."""
    test_cases = problem["test_cases"]
    total = len(test_cases)
    grader = {
        "entry": problem["function_name"],
        "kind": "stack" if problem.get("grader") == "stack" else "function",
    }
    marker = f"__ALT_RESULT_{secrets.token_hex(8)}__"
    harness = (
        _HARNESS.replace("__ALT_TESTS__", json.dumps(test_cases))
        .replace("__ALT_MARKER__", json.dumps(marker))
        .replace("__ALT_GRADER__", json.dumps(grader))
    )
    js = f"{code}\n{harness}"

    ok, stdout, stderr = _run_js(js, timeout=timeout)
    if marker not in stdout:
        msg = _first_error_line(stderr) if stderr else (stdout.strip()[:300] or "no output")
        if not ok and not stderr:
            msg = stdout[:300]
        return {"correct": False, "tests_passed": 0, "tests_total": total, "errors": [msg]}

    try:
        results = json.loads(stdout.split(marker, 1)[1])
    except (json.JSONDecodeError, IndexError):
        return {"correct": False, "tests_passed": 0, "tests_total": total, "errors": ["Could not read grader output"]}

    passed = 0
    errors: list[str] = []
    for i, (tc, r) in enumerate(zip(test_cases, results)):
        if r.get("pass"):
            passed += 1
        elif "error" in r:
            errors.append(f"Test {i + 1}: {r['error']}")
        else:
            errors.append(f"Test {i + 1}: expected {json.dumps(tc['expected'])}, got {r.get('got')}")

    return {"correct": passed == total, "tests_passed": passed, "tests_total": total, "errors": errors}


def _first_error_line(stderr: str) -> str:
    """Pull the most useful line (e.g. 'SyntaxError: Unexpected token') out of a Node trace."""
    for line in stderr.splitlines():
        stripped = line.strip()
        if stripped and ("Error" in stripped.split(":")[0] or stripped.startswith("Timeout")):
            return stripped[:300]
    return stderr.strip()[:300]


@lru_cache(maxsize=1)
def _permission_flag() -> str | None:
    """Return the Node permission-model flag this Node supports, if any."""
    for flag in ("--permission", "--experimental-permission"):
        try:
            r = subprocess.run(["node", flag, "-e", "0"], capture_output=True, timeout=10)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        if r.returncode == 0:
            return flag
    return None


def _run_js(js_code: str, timeout: float = 5.0) -> tuple[bool, str, str]:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".js", delete=False) as f:
            f.write(js_code)
            tmp_path = f.name

        cmd = ["node", "--max-old-space-size=128"]
        flag = _permission_flag()
        if flag:
            cmd += [flag, f"--allow-fs-read={tmp_path}"]
        cmd.append(tmp_path)

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={"PATH": os.environ.get("PATH", ""), "NODE_OPTIONS": ""},
        )
        return result.returncode == 0, result.stdout[-20000:], result.stderr[-2000:]
    except subprocess.TimeoutExpired:
        return False, "", "Timeout: code took too long to execute (possible infinite loop)"
    except FileNotFoundError:
        return False, "", "Error: Node.js not found; install Node.js to evaluate submissions"
    except Exception as e:  # pragma: no cover - defensive
        return False, "", f"Error: {str(e)[:300]}"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
