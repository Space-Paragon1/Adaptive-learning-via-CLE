"""Grade every problem's reference solution; exit non-zero if any fails.

Used as a smoke test inside the backend Docker image:
    docker compose run --rm --no-deps --entrypoint python backend scripts/check_grader.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.problems import PROBLEM_BANK  # noqa: E402
from app.reference_solutions import REFERENCE_SOLUTIONS  # noqa: E402
from app.sequencer import grade  # noqa: E402


def main() -> int:
    failures = []
    for p in PROBLEM_BANK:
        result = grade(p, REFERENCE_SOLUTIONS[p["id"]])
        if not result["correct"]:
            failures.append((p["id"], result["errors"]))
    print(f"{len(PROBLEM_BANK) - len(failures)}/{len(PROBLEM_BANK)} problems gradable")
    for pid, errs in failures:
        print(f"  FAIL {pid}: {errs}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
