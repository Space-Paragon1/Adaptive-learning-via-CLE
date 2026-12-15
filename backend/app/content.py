"""The problem bank, loaded from versioned YAML under ``backend/content/``.

    content/skills.yaml            the skill graph: id, title, prerequisites
    content/problems/<unit>.yaml   the items of one unit (one file per main skill)

Each item has:

* ``id``, ``version`` (bump it whenever tests or the task change, so logged
  submissions say which version they answered), ``title``, ``description``,
  ``difficulty`` 1-5;
* ``skills``: the skills it practises, main skill first; ``prerequisites``:
  skills to master before it (default: the main skill's prerequisites);
* ``language``: ``javascript`` (default) or ``python``;
* ``function_name`` and ``grader`` (``function``, or ``class`` for method
  calls on one instance), ``starter_code``, ``hints``;
* ``test_cases`` (shown to the learner) and ``hidden_tests`` (run on submit,
  never sent, so passing means solving, not pattern-matching the examples);
* ``reference_solution``: never sent. It must pass every test
  (tests/test_grader.py), and its ``// SUBGOAL: ...`` (Python: ``# SUBGOAL: ...``) comments label the
  steps that worked examples and Parsons problems are built from.

Loading validates the whole bank (unique ids, known skills, an acyclic skill
graph, enough tests) and fails loudly: a broken bank never half-loads.
``scripts/fill_expected.py`` fills a test's missing ``expected`` by running
the reference solution, for authoring.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, model_validator

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"
MIN_VISIBLE_TESTS = 2
MIN_HIDDEN_TESTS = 2


class Skill(BaseModel):
    id: str
    title: str
    prerequisites: list[str] = []


class TestCase(BaseModel):
    input: list[Any]
    expected: Any = None


class Hint(BaseModel):
    id: str
    text: str
    level: int = Field(ge=1, le=3)


class Item(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    version: int = Field(ge=1)
    title: str
    description: str
    difficulty: int = Field(ge=1, le=5)
    skills: list[str] = Field(min_length=1)
    prerequisites: list[str] | None = None
    function_name: str = Field(pattern=r"^[A-Za-z_$][A-Za-z0-9_$]*$")
    grader: Literal["function", "class"] = "function"
    # The item's programming language; Python items are graded by runner/harness.py.
    language: Literal["javascript", "python"] = "javascript"
    starter_code: str
    test_cases: list[TestCase] = Field(min_length=MIN_VISIBLE_TESTS)
    hidden_tests: list[TestCase] = Field(min_length=MIN_HIDDEN_TESTS)
    hints: list[Hint] = []
    reference_solution: str

    @model_validator(mode="after")
    def _expected_present(self) -> Item:
        for t in [*self.test_cases, *self.hidden_tests]:
            if "expected" not in t.model_fields_set:
                raise ValueError(f"{self.id}: a test has no expected value (run scripts/fill_expected.py)")
        return self


class ContentError(ValueError):
    pass


def _check_graph(skills: dict[str, Skill]) -> None:
    for s in skills.values():
        for p in s.prerequisites:
            if p not in skills:
                raise ContentError(f"skill {s.id}: unknown prerequisite {p}")
    state: dict[str, int] = {}

    def visit(sid: str, path: list[str]) -> None:
        if state.get(sid) == 1:
            raise ContentError("skill graph has a cycle: " + " -> ".join([*path, sid]))
        if state.get(sid) == 2:
            return
        state[sid] = 1
        for p in skills[sid].prerequisites:
            visit(p, [*path, sid])
        state[sid] = 2

    for sid in skills:
        visit(sid, [])


def load(root: Path = CONTENT_DIR) -> tuple[dict[str, Skill], list[Item], str]:
    """(skills, items in file then file-order, bank version hash). Raises ContentError."""
    raw_skills = yaml.safe_load((root / "skills.yaml").read_text())
    skills = {s["id"]: Skill(**s) for s in raw_skills}
    _check_graph(skills)
    digest = hashlib.sha256()
    items: list[Item] = []
    seen: set[str] = set()
    for path in sorted((root / "problems").glob("*.yaml")):
        text = path.read_text()
        digest.update(path.name.encode() + b"\0" + text.encode())
        for raw in yaml.safe_load(text) or []:
            try:
                item = Item(**raw)
            except Exception as e:
                raise ContentError(f"{path.name}: {raw.get('id', '?')}: {e}") from e
            if item.id in seen:
                raise ContentError(f"duplicate item id {item.id}")
            seen.add(item.id)
            for s in [*item.skills, *(item.prerequisites or [])]:
                if s not in skills:
                    raise ContentError(f"{item.id}: unknown skill {s}")
            if item.prerequisites is None:
                item.prerequisites = list(skills[item.skills[0]].prerequisites)
            items.append(item)
    if not items:
        raise ContentError(f"no items under {root / 'problems'}")
    return skills, items, digest.hexdigest()[:12]


def as_problem(item: Item) -> dict:
    """The dict the rest of the app uses (``concepts`` and ``category`` kept for older code)."""
    d = item.model_dump()
    d["test_cases"] = [t.model_dump() for t in item.test_cases]
    d["hidden_tests"] = [t.model_dump() for t in item.hidden_tests]
    d["concepts"] = list(item.skills)
    d["category"] = item.skills[0]
    return d


@lru_cache(maxsize=1)
def bank() -> tuple[dict[str, Skill], list[dict], str]:
    skills, items, version = load()
    # Easiest first, then in the skill graph's order: the order lists and fallbacks use.
    rank = {sid: n for n, sid in enumerate(skills)}
    items.sort(key=lambda i: (i.difficulty, rank[i.skills[0]]))
    return skills, [as_problem(i) for i in items], version
