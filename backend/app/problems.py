"""The problem bank: versioned YAML under ``backend/content/`` (see app/content.py).

``PROBLEM_BANK`` keeps the order of the content files (units by name, items in
file order). Items carry their hidden tests and reference solution; the API's
response models (schemas.ProblemOut) never include either.
"""

from .content import bank

SKILLS, PROBLEM_BANK, BANK_VERSION = bank()
_BY_ID = {p["id"]: p for p in PROBLEM_BANK}


def get_problem(problem_id: str) -> dict | None:
    return _BY_ID.get(problem_id)


def get_all_problems() -> list[dict]:
    return PROBLEM_BANK
