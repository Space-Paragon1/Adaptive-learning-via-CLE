"""Per-skill mastery: an Elo / one-parameter IRT model.

Each learner has an ability ``theta`` per skill (``backend/content/skills.yaml``);
each item has a fixed difficulty ``b`` from its 1-5 content difficulty. The chance of
a correct submission is ``sigmoid(theta - b)``. After each graded submission every
skill the item exercises moves by ``K * w * (correct - p)``:

* ``K`` starts large and shrinks with the learner's attempts on that skill, so early
  evidence moves the estimate fast and later evidence refines it;
* ``w`` is the weight of the evidence: 1 for the item's main skill and 0.5 for the
  others, times ``1 - support``, where ``support`` is the most help the learner had
  in view for that item (app/item_types.py SUPPORT: a correct Parsons answer after
  a worked example says little about writing the code unaided).

Elo was chosen over Bayesian Knowledge Tracing because it needs no per-skill fitted
parameters and works with very little data, which is where this project is.
``mastery`` is the predicted chance of solving a middle-difficulty (3) item unaided.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import item_types, models
from .problems import SKILLS
from .timestamps import now_ms

K_START = 0.6
K_MIN = 0.15
SECONDARY_WEIGHT = 0.5
LOW, HIGH = 0.4, 0.7  # mastery band edges


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def item_b(difficulty: int) -> float:
    """Difficulty 1..5 on the logit scale: 3 is 0, each level one logit."""
    return float(difficulty - 3)


def mastery_of(theta: float) -> float:
    return sigmoid(theta - item_b(3))


def band(mastery: float) -> str:
    return "low" if mastery < LOW else "high" if mastery >= HIGH else "mid"


def k_for(attempts: int) -> float:
    return max(K_MIN, K_START / (1.0 + 0.1 * attempts))


@dataclass
class SkillState:
    skill: str
    theta: float = 0.0
    attempts: int = 0

    @property
    def mastery(self) -> float:
        return mastery_of(self.theta)


def states(db: Session, user_id: str) -> dict[str, SkillState]:
    """Every skill's state for ``user_id``; skills never practised start at theta 0."""
    out = {s: SkillState(s) for s in SKILLS}
    for row in db.execute(select(models.SkillMastery).where(models.SkillMastery.user_id == user_id)).scalars():
        out[row.skill] = SkillState(row.skill, row.theta, row.attempts)
    return out


def support_seen(db: Session, session_id: str, problem_id: str, item_type: str) -> float:
    """The most support the learner had for ``problem_id`` in this session, the submission's own included."""
    shown = db.execute(
        select(models.ItemPresentation.item_type).where(
            models.ItemPresentation.session_id == session_id,
            models.ItemPresentation.problem_id == problem_id,
        )
    ).scalars().all()
    return max([item_types.SUPPORT.get(t, 0.0) for t in [*shown, item_type]])


def update(db: Session, user_id: str, problem: dict, correct: bool, support: float = 0.0) -> dict[str, float]:
    """Apply one graded submission. Returns the new mastery per updated skill. The caller commits."""
    b = item_b(problem["difficulty"])
    rows = {r.skill: r for r in db.execute(
        select(models.SkillMastery).where(models.SkillMastery.user_id == user_id,
                                          models.SkillMastery.skill.in_(problem["skills"]))
    ).scalars()}
    out = {}
    for n, skill in enumerate(problem["skills"]):
        row = rows.get(skill)
        if row is None:
            row = models.SkillMastery(user_id=user_id, skill=skill, theta=0.0, attempts=0)
            db.add(row)
        weight = (1.0 if n == 0 else SECONDARY_WEIGHT) * (1.0 - support)
        p = sigmoid(row.theta - b)
        row.theta = row.theta + k_for(row.attempts) * weight * ((1.0 if correct else 0.0) - p)
        row.attempts += 1
        row.updated_ms = now_ms()
        out[skill] = mastery_of(row.theta)
    db.flush()  # sessions don't autoflush: make the new rows visible to the next update
    return out
