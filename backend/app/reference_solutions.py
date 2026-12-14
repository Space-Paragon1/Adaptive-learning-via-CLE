"""Reference solutions, by problem id (from the content files; never sent to clients).

Every one must pass all of its problem's tests, visible and hidden, through the
real grader (tests/test_grader.py, scripts/check_grader.py).
"""

from .problems import PROBLEM_BANK

REFERENCE_SOLUTIONS: dict[str, str] = {p["id"]: p["reference_solution"] for p in PROBLEM_BANK}
