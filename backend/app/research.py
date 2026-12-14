"""Analyses for the researcher dashboard: arm balance and per-problem load.

**Balance** (is randomisation working?):

* *Sample ratio mismatch*: a chi-squared goodness-of-fit test of how many
  participants each arm has against its configured weight. A very small
  p-value (< 0.01) means assignment or data collection is broken, and results
  shouldn't be trusted until that is understood.
* *Strata*: participants per arm within each pre-test band.
* *Pre-test equivalence*: the largest standardized mean difference (Hedges' g)
  in pre-test score between any two arms. Following the What Works
  Clearinghouse, |g| ≤ 0.05 is equivalent, up to 0.25 needs the pre-test as a
  covariate, and above 0.25 the arms aren't comparable.

**Per-problem load**: each session's load is estimated every ``STEP_MS`` while
the learner was active, and each sample is attributed to the problem they
were on (the last ``problem_id`` seen). The result is, per problem and arm,
the number of samples and learners, the mean load score and the share of
samples rated HIGH.
"""
from __future__ import annotations

import logging
import math
from bisect import bisect_right
from collections import defaultdict
from itertools import combinations
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .experiments import parse_config
from .features import WINDOW_MS, SessionWindows
from .problems import get_problem

logger = logging.getLogger(__name__)

STEP_MS = 10_000
SRM_ALPHA = 0.01
SMD_EQUIVALENT = 0.05
SMD_ADJUST = 0.25
ALL = "all"


def _mean_sd(xs: list[float]) -> tuple[float, float]:
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
    return m, sd


def hedges_g(a: list[float], b: list[float]) -> float | None:
    """Standardized mean difference with small-sample correction; None when undefined."""
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return None
    (ma, sa), (mb, sb) = _mean_sd(a), _mean_sd(b)
    pooled = math.sqrt(((na - 1) * sa**2 + (nb - 1) * sb**2) / (na + nb - 2))
    if pooled == 0:
        return 0.0 if ma == mb else None
    return (ma - mb) / pooled * (1 - 3 / (4 * (na + nb) - 9))


def srm_p_value(observed: dict[str, int], weights: dict[str, int]) -> float | None:
    """Chi-squared goodness-of-fit p-value of arm sizes against their weights."""
    total = sum(observed.get(v, 0) for v in weights)
    if total == 0 or len(weights) < 2:
        return None
    from scipy.stats import chisquare

    wsum = sum(weights.values())
    f_obs = [observed.get(v, 0) for v in weights]
    f_exp = [total * w / wsum for w in weights.values()]
    return round(float(chisquare(f_obs, f_exp).pvalue), 4)


def balance(db: Session, exp: models.Experiment) -> dict[str, Any]:
    """Balance checks for one experiment (2 queries)."""
    A, T = models.ExperimentAssignment, models.StudyStep
    rows = db.execute(
        select(A.user_id, A.variant, A.stratum).where(A.experiment_id == exp.id, A.user_id.is_not(None))
    ).all()
    cfg = parse_config(exp.config or {})
    weights = {v: c.weight for v, c in cfg.variants.items()} if cfg else {}
    arms = list(weights) or sorted({r.variant for r in rows})

    observed = {v: 0 for v in arms}
    strata: dict[str, dict[str, int]] = defaultdict(lambda: {v: 0 for v in arms})
    for r in rows:
        observed[r.variant] = observed.get(r.variant, 0) + 1
        strata[r.stratum or "unknown"][r.variant] = strata[r.stratum or "unknown"].get(r.variant, 0) + 1

    variant_of = {r.user_id: r.variant for r in rows}
    pre: dict[str, list[float]] = {v: [] for v in observed}
    for s in db.execute(select(T).where(T.experiment_id == exp.id, T.step == "pretest")).scalars():
        v = variant_of.get(s.user_id)
        if v is not None and s.score is not None and s.max_score:
            pre[v].append(s.score / s.max_score)

    pairs = [(a, b, hedges_g(pre[a], pre[b])) for a, b in combinations(sorted(pre), 2)]
    defined = [(a, b, g) for a, b, g in pairs if g is not None]
    worst = max(defined, key=lambda p: abs(p[2]), default=None)
    if worst is None:
        verdict = "not_enough_data"
    elif abs(worst[2]) <= SMD_EQUIVALENT:
        verdict = "equivalent"
    elif abs(worst[2]) <= SMD_ADJUST:
        verdict = "adjust_for_pretest"
    else:
        verdict = "not_equivalent"

    p = srm_p_value(observed, weights) if weights else None
    total_w = sum(weights.values())
    return {
        "participants": observed,
        "expected_share": {v: round(w / total_w, 3) for v, w in weights.items()} if total_w else {},
        "srm_p_value": p,
        "srm_suspected": p is not None and p < SRM_ALPHA,
        "strata": dict(strata),
        "pretest": {v: {"n": len(xs), "mean": round(_mean_sd(xs)[0], 3) if xs else None} for v, xs in pre.items()},
        "pretest_max_smd": None if worst is None else {"arms": [worst[0], worst[1]], "g": round(worst[2], 3)},
        "pretest_verdict": verdict,
    }


def _session_samples(windows: SessionWindows, step_ms: int, predict,
                     featurize=None) -> list[tuple[str, float, str]]:
    """(problem_id, load score, label) every ``step_ms`` while the learner was active.

    ``featurize(windows, t)`` builds the model input (default: the 10 s window).
    """
    if featurize is None:
        def featurize(w, t):
            return w.features(t)
    events = windows.events
    if not events:
        return []
    # The problem the learner was on at each event.
    current: list[str | None] = []
    pid: str | None = None
    for e in events:
        p = (e.payload or {}).get("problem_id")
        if p:
            pid = str(p)
        current.append(pid)

    out: list[tuple[str, float, str]] = []
    ts = windows._event_ts
    t = events[0].ts_ms + step_ms
    end = events[-1].ts_ms
    while t <= end + step_ms:
        last = bisect_right(ts, t) - 1
        # Active: at least one event in (t - WINDOW_MS, t].
        active = last >= 0 and bisect_right(ts, t - WINDOW_MS) <= last
        pid_at = current[last] if last >= 0 else None
        if active and pid_at:
            score, _, label, _ = predict(featurize(windows, t))
            out.append((pid_at, float(score), str(label).upper()))
        t += step_ms
    return out


def problem_load(db: Session, experiment_id: str | None = None, step_ms: int = STEP_MS,
                 max_sessions: int = 500) -> dict[str, Any]:
    """Per-problem load, by arm when an experiment is given (2 queries per session)."""
    from .load_features import LoadFeatures
    from .ml_inference import predict_load

    Sess, A = models.Session, models.ExperimentAssignment
    arm_of: dict[str, str] = {}
    q = select(Sess.id, Sess.user_id).order_by(Sess.created_at.desc()).limit(max_sessions)
    if experiment_id:
        arm_of = {u: v for u, v in db.execute(
            select(A.user_id, A.variant).where(A.experiment_id == experiment_id, A.user_id.is_not(None))
        ).all()}
        q = q.where(Sess.user_id.in_(list(arm_of)))
    sessions = db.execute(q).all()

    # (problem, arm) -> scores, high count, learners
    scores: dict[tuple[str, str], list[float]] = defaultdict(list)
    highs: dict[tuple[str, str], int] = defaultdict(int)
    learners: dict[tuple[str, str], set] = defaultdict(set)
    lf = LoadFeatures(db)
    for sid, uid in sessions:
        arm = arm_of.get(uid) if experiment_id else None
        def featurize(w, t, uid=uid):
            return lf.from_windows(w, uid, t)
        for pid, score, label in _session_samples(SessionWindows(db, sid), step_ms, predict_load, featurize):
            for col in ([arm, ALL] if arm else [ALL]):
                scores[(pid, col)].append(score)
                highs[(pid, col)] += label == "HIGH"
                learners[(pid, col)].add(uid or sid)

    columns = ([*sorted(set(arm_of.values())), ALL] if experiment_id else [ALL])
    problems = []
    for pid in sorted({p for p, _ in scores}):
        meta = get_problem(pid) or {}
        cells = {}
        for col in columns:
            xs = scores.get((pid, col))
            if xs:
                cells[col] = {"samples": len(xs), "learners": len(learners[(pid, col)]),
                              "mean_load": round(sum(xs) / len(xs), 3),
                              "high_share": round(highs[(pid, col)] / len(xs), 3)}
        problems.append({"problem_id": pid, "title": meta.get("title", pid),
                         "difficulty": meta.get("difficulty"), "cells": cells})
    problems.sort(key=lambda p: (p["difficulty"] is None, p["difficulty"] or 0, p["title"]))
    return {"step_s": step_ms / 1000, "columns": columns, "sessions": len(sessions), "problems": problems}
