"""The next instructional move, from cognitive load and mastery together.

Context = (load label, mastery band of the current item's main skill). The rules
(docs/ROADMAP.md, Phase 4) give the moves that suit each context, best first:

    HIGH load + low mastery   -> worked example, Parsons problem
    HIGH load + mid mastery   -> subgoal walkthrough, level-1 hint
    HIGH load + high mastery  -> level-1 hint
    LOW load  + high mastery  -> harder item / new skill
    anything else             -> continue (stay in the zone)

Two policies choose among those moves:

* ``rules``  always the first move (propensity 1);
* ``off``    always "continue" (a control arm), logged the same way;
* ``bandit`` Thompson sampling: each (context, move) has a Beta posterior on its
  reward, one draw per move, the highest wins. The rules' set bounds what it
  explores, so it never shows a worked example to a learner who is cruising.
  Its propensity, the chance this draw picks the move, is estimated with 2 000
  more draws from the same posteriors.

Every decision is logged in ``policy_decisions`` with its context, candidates,
move and propensity. Its reward (1 if the learner's next graded submission in the
session is correct, else 0) is filled in when that submission arrives. That is what
``ips_report`` needs to estimate, offline, how another policy would have done.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import learner_model, models
from .timestamps import now_ms

ACTIONS = ("worked_example", "parsons", "subgoals", "hint", "harder", "continue")
# How the client carries out each move (an item type to present, or none).
ITEM_TYPE_FOR = {"worked_example": "worked", "parsons": "parsons", "subgoals": "subgoals"}
PROPENSITY_DRAWS = 2000


def candidates(load: str | None, mastery_band: str) -> list[str]:
    """The moves that suit the context, best first."""
    if load == "HIGH":
        return {"low": ["worked_example", "parsons"],
                "mid": ["subgoals", "hint"],
                "high": ["hint"]}[mastery_band]
    if load == "LOW" and mastery_band == "high":
        return ["harder"]
    return ["continue"]


def context_key(load: str | None, mastery_band: str) -> str:
    return f"{load or 'NONE'}:{mastery_band}"


def posteriors(db: Session, context: str) -> dict[str, tuple[int, int]]:
    """(successes, failures) per move in ``context``, from rewarded decisions."""
    D = models.PolicyDecision
    rows = db.execute(
        select(D.action, func.sum(D.reward), func.count())
        .where(D.context == context, D.reward.is_not(None)).group_by(D.action)
    ).all()
    return {a: (int(s or 0), int(n) - int(s or 0)) for a, s, n in rows}


def thompson(cands: list[str], post: dict[str, tuple[int, int]], rng: np.random.Generator) -> tuple[str, float]:
    """One Thompson draw over ``cands``, and the chance that a draw picks that move."""
    if len(cands) == 1:
        return cands[0], 1.0
    a = np.array([1 + post.get(c, (0, 0))[0] for c in cands], dtype=float)
    b = np.array([1 + post.get(c, (0, 0))[1] for c in cands], dtype=float)
    choice = int(np.argmax(rng.beta(a, b)))
    draws = rng.beta(a[:, None], b[:, None], size=(len(cands), PROPENSITY_DRAWS))
    propensity = float(np.mean(np.argmax(draws, axis=0) == choice))
    return cands[choice], max(propensity, 1.0 / PROPENSITY_DRAWS)


@dataclass
class Decision:
    id: int
    action: str
    item_type: str | None
    policy: str
    propensity: float
    load: str | None
    mastery: float
    mastery_band: str
    candidates: list[str]


def decide(db: Session, session_id: str, user_id: str, problem: dict, load: str | None,
           policy: str = "rules", trigger: str = "manual", rng: np.random.Generator | None = None) -> Decision:
    """Choose and log the next move for ``problem``. The caller commits."""
    skill = problem["skills"][0]
    mastery = learner_model.states(db, user_id)[skill].mastery
    mband = learner_model.band(mastery)
    cands = candidates(load, mband)
    ctx = context_key(load, mband)
    if policy == "off":  # a control arm: logged like the others, never acts
        cands, ctx = ["continue"], "OFF"
    if policy == "bandit":
        rng = rng or np.random.default_rng(random.SystemRandom().getrandbits(64))
        action, propensity = thompson(cands, posteriors(db, ctx), rng)
    else:
        action, propensity = cands[0], 1.0
    row = models.PolicyDecision(
        session_id=session_id, user_id=user_id, problem_id=problem["id"], skill=skill, ts_ms=now_ms(),
        trigger=trigger, load_label=load, mastery=mastery, context=ctx, policy=policy,
        candidates=cands, action=action, propensity=propensity,
    )
    db.add(row)
    db.flush()
    return Decision(row.id, action, ITEM_TYPE_FOR.get(action), policy, propensity, load, mastery, mband, cands)


def reward_open(db: Session, session_id: str, correct: bool) -> int:
    """Give every unrewarded decision of the session this submission's outcome. The caller commits."""
    D = models.PolicyDecision
    open_ = db.execute(select(D).where(D.session_id == session_id, D.reward.is_(None))).scalars().all()
    for d in open_:
        d.reward = 1 if correct else 0
        d.rewarded_ms = now_ms()
    db.flush()
    return len(open_)


def ips_report(db: Session) -> dict:
    """Logged decisions per context and move, and inverse-propensity estimates of each policy's value.

    ``logged``: the mean reward the logging policies got. For ``rules`` (always the first
    candidate) the estimate is mean(reward * [action == first] / propensity) over every
    rewarded decision: unbiased when every logged move had a known, non-zero propensity.
    Self-normalised (SNIPS) values are given too; they have less variance.
    """
    D = models.PolicyDecision
    logged = db.execute(select(D).where(D.reward.is_not(None))).scalars().all()
    # (context, action, candidates, propensity, reward) of each rewarded decision.
    rows = [(r.context, r.action, list(r.candidates), r.propensity, int(r.reward or 0)) for r in logged]
    by: dict[tuple[str, str], list[int]] = defaultdict(list)
    for ctx, action, _, _, reward in rows:
        by[(ctx, action)].append(reward)
    cells = [{"context": c, "action": a, "n": len(v), "mean_reward": sum(v) / len(v)}
             for (c, a), v in sorted(by.items())]
    n = len(rows)
    if n == 0:
        return {"n": 0, "cells": [], "logged_value": None, "estimates": {}}

    def estimate(target: Callable[[list[str]], str]) -> dict:
        w = [(1.0 / prop if target(cands) == action else 0.0) for _, action, cands, prop, _ in rows]
        total = sum(wi * reward for wi, (*_, reward) in zip(w, rows, strict=True))
        return {"ips": total / n, "snips": total / sum(w) if sum(w) else None, "matched": sum(1 for x in w if x)}

    estimates = {"rules": estimate(lambda cands: cands[0])}
    for a in ACTIONS:
        def prefer(cands: list[str], a: str = a) -> str:
            return a if a in cands else cands[0]
        estimates[f"always_{a}_when_allowed"] = estimate(prefer)
    return {"n": n, "cells": cells, "logged_value": sum(r[-1] for r in rows) / n, "estimates": estimates}
