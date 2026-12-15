"""Item types from cognitive load theory, derived from one annotated reference solution.

Every content item's ``reference_solution`` marks its steps with ``// SUBGOAL: <label>``
comments. From that single source this module builds:

* ``worked``      the full solution with its subgoal labels, to study;
* ``subgoals``    the same solution as a step-by-step walkthrough (line ranges per step);
* ``faded``       the solution with the last ``level`` steps blanked out to ``// TODO``;
* ``completion``  the solution with one central step blanked out;
* ``parsons``     the solution's code lines shuffled, to put back in order;
* ``full``        the plain problem (starter code only).

They run from most to least support, which is the order a fading sequence walks.
Faded and completion starters keep the code well-formed: a step's blank stops at the
first line that closes an enclosing scope, and trailing lines are left in place until
the blanked lines' brackets balance, so the student never has to repair structure
they did not write.
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass

ITEM_TYPES = ("worked", "subgoals", "parsons", "completion", "faded", "full")
# How much of the solution each type hands over (1 = all of it); used by the policy
# and to discount mastery evidence that was earned with the answer in view.
SUPPORT = {"worked": 1.0, "subgoals": 1.0, "parsons": 0.6, "completion": 0.4, "faded": 0.5, "full": 0.0}

# "// SUBGOAL: ..." in JavaScript, "# SUBGOAL: ..." in Python.
_SUBGOAL = re.compile(r"^(\s*)(//|#)\s*SUBGOAL:\s*(.+?)\s*$")
_OPEN, _CLOSE = "([{", ")]}"


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _balance(lines: list[str], comment: str = "//") -> int:
    """Open minus close brackets, ignoring string literals and line comments (roughly)."""
    n = 0
    for line in lines:
        code = re.sub(re.escape(comment) + r".*$", "", re.sub(r"(['\"`])(?:\\.|(?!\1).)*\1", '""', line))
        n += sum(code.count(c) for c in _OPEN) - sum(code.count(c) for c in _CLOSE)
    return n


def _opens_outside(lines: list[str], body: list[int]) -> bool:
    """Python: whether a block header (``...:``) in ``body`` has its block run past ``body``.

    Blanking such a header would orphan its indented lines, as dropping an unbalanced
    ``{`` would in JavaScript.
    """
    for j in body:
        code = re.sub(r"#.*$", "", re.sub(r"(['\"])(?:\\.|(?!\1).)*\1", '""', lines[j])).rstrip()
        if not code.endswith(":"):
            continue
        k = j + 1
        while k < len(lines) and (not lines[k].strip() or _indent(lines[k]) > _indent(lines[j])):
            k += 1
        last = k - 1
        while last > j and not lines[last].strip():
            last -= 1
        if last > body[-1]:
            return True
    return False


@dataclass
class Step:
    label: str
    comment: int  # index of the SUBGOAL comment line
    end: int  # one past the step's last line (next comment, a scope close or EOF)
    blank: tuple[int, int] | None  # lines a TODO may replace, or None if none can go
    comment_marker: str = "//"  # "//" (JavaScript) or "#" (Python)


def steps(solution: str) -> tuple[list[str], list[Step]]:
    lines = solution.rstrip("\n").split("\n")
    marks = [(i, m) for i, line in enumerate(lines) if (m := _SUBGOAL.match(line))]
    out: list[Step] = []
    for k, (i, m) in enumerate(marks):
        stop = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
        depth, marker = len(m.group(1)), m.group(2)
        end = i + 1
        while end < stop and (not lines[end].strip() or _indent(lines[end]) >= depth):
            end += 1
        body = list(range(i + 1, end))
        while body and _balance([lines[j] for j in body], marker) != 0:
            body.pop()
        while marker == "#" and body and _opens_outside(lines, body):
            body.pop()
        while body and not lines[body[-1]].strip():
            body.pop()
        out.append(Step(m.group(3), i, end, (body[0], body[-1] + 1) if body else None, marker))
    return lines, out


def _blank(lines: list[str], chosen: list[Step]) -> str:
    """Replace each chosen step's label and blankable lines with one TODO line."""
    todo: dict[int, Step] = {}
    drop: set[int] = set()
    for s in chosen:
        assert s.blank is not None
        todo[s.comment] = s
        drop.update(range(*s.blank))
    out: list[str] = []
    for i, line in enumerate(lines):
        if i in todo:
            step = todo[i]
            # A Python block can't hold only a comment, so the TODO is a ``pass`` statement.
            todo_line = (f"pass  # TODO: {step.label}" if step.comment_marker == "#"
                         else f"// TODO: {step.label}")
            out.append(f"{' ' * _indent(line)}{todo_line}")
        elif i not in drop:
            out.append(line)
    return "\n".join(out) + "\n"


def blankable(solution: str) -> list[Step]:
    return [s for s in steps(solution)[1] if s.blank]


def faded(solution: str, level: int) -> str:
    """Blank the last ``level`` blankable steps (clamped to 1..all)."""
    lines, all_steps = steps(solution)
    cands = [s for s in all_steps if s.blank]
    if not cands:
        return solution
    level = max(1, min(level, len(cands)))
    return _blank(lines, cands[-level:])


def completion(solution: str) -> str:
    """Blank the largest blankable step: the one the item is really about."""
    lines, all_steps = steps(solution)
    cands = [s for s in all_steps if s.blank]
    if not cands:
        return solution
    core = max(cands, key=lambda s: (s.blank[1] - s.blank[0], -s.comment))  # type: ignore[index]
    return _blank(lines, [core])


def parsons_lines(solution: str, seed: str) -> list[dict]:
    """The solution's code lines (labels and blanks dropped) in a seeded shuffle.

    Each line keeps its indent so a correct order rebuilds working code; the
    ``id`` is a hash, so it gives the order away no more than the shuffle does.
    """
    code = [(i, line) for i, line in enumerate(solution.rstrip("\n").split("\n"))
            if line.strip() and not _SUBGOAL.match(line)]
    def key(n: int) -> str:
        return hashlib.sha256(f"{seed}:{n}".encode()).hexdigest()[:8]

    items = [{"id": key(n), "text": line.strip(), "indent": _indent(line)} for n, (_, line) in enumerate(code)]
    rng = random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))  # noqa: S311 (a shuffle, not a secret)
    shuffled = items[:]
    for _ in range(10):
        rng.shuffle(shuffled)
        if len(shuffled) < 2 or shuffled != items:
            break
    return shuffled


def view(problem: dict, item_type: str, level: int = 1, seed: str = "") -> dict:
    """What the client needs to present ``problem`` as ``item_type``."""
    sol = problem["reference_solution"]
    n = len(blankable(sol))
    out: dict = {"problem_id": problem["id"], "item_type": item_type, "level": None,
                 "max_level": n, "support": SUPPORT[item_type],
                 "starter_code": problem["starter_code"], "code": None, "steps": None, "lines": None}
    if item_type in ("worked", "subgoals"):
        lines, st = steps(sol)
        out["code"] = "\n".join(lines) + "\n"
        out["steps"] = [{"label": s.label, "start": s.comment, "end": s.end} for s in st]
    elif item_type == "faded":
        out["level"] = max(1, min(level, n)) if n else None
        out["starter_code"] = faded(sol, level)
    elif item_type == "completion":
        out["starter_code"] = completion(sol)
    elif item_type == "parsons":
        out["lines"] = parsons_lines(sol, f"{problem['id']}:{seed}")
    return out
