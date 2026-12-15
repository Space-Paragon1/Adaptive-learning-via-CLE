"""Objective anchor: a within-person easy-vs-hard manipulation.

Self-reported effort is the only label the load model is trained on, so it
can't also be the only evidence that the model works. The anchor adds one we
control: at the start of a study's learning phase every participant works on
``anchor_pairs`` known-easy (difficulty 1) and known-hard (difficulty 4)
problems, in counterbalanced order (ABBA or BAAB, so neither practice nor
fatigue favours one condition). A valid load estimate should be higher during
the hard trials than the easy ones *within the same person*.

A trial ends when its problem is solved or after ``TRIAL_CAP_MS``, after which
the learner may move on, so a hard item can't stall the session. Trials are
the same in every arm: the anchor runs before arm-specific sequencing.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .problems import get_all_problems, get_problem
from .timestamps import now_ms

TRIAL_CAP_MS = 4 * 60_000
EASY, HARD = 1, 4


def _digest(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256(":".join(parts).encode()).digest()[:8], "big")


def plan(user_id: str, experiment_id: str, pairs: int) -> list[tuple[str, str]]:
    """The participant's anchor trials: [(condition, problem_id)], counterbalanced and fixed."""
    h = _digest(experiment_id, user_id)
    js = [p for p in get_all_problems() if p.get("language", "javascript") == "javascript"]
    easy = [p["id"] for p in js if p["difficulty"] == EASY]
    hard = [p["id"] for p in js if p["difficulty"] == HARD]
    # A per-person rotation of each pool, so items vary across people.
    easy = easy[h % len(easy):] + easy[:h % len(easy)]
    hard = hard[(h >> 8) % len(hard):] + hard[:(h >> 8) % len(hard)]
    block = ["easy", "hard", "hard", "easy"] if h % 2 == 0 else ["hard", "easy", "easy", "hard"]
    order = (block * math.ceil(pairs / 2))[: 2 * pairs]
    picks = {"easy": iter(easy), "hard": iter(hard)}
    return [(c, next(picks[c])) for c in order]


def trials(db: Session, experiment_id: str, user_id: str) -> list[models.AnchorTrial]:
    T = models.AnchorTrial
    return list(db.execute(
        select(T).where(T.experiment_id == experiment_id, T.user_id == user_id).order_by(T.position)
    ).scalars())


def next_anchor_problem(db: Session, exp: models.Experiment, pairs: int, user_id: str, session_id: str,
                        solved: set[str]) -> tuple[dict, models.AnchorTrial] | None:
    """The anchor problem to serve now, or None once the block is over.

    Closes the open trial when its problem was solved or its time ran out, and
    opens the next one. Call it only during the learning phase.
    """
    done = trials(db, exp.id, user_id)
    now = now_ms()
    current = done[-1] if done else None
    if current is not None and current.ended_at_ms is None:
        if current.problem_id in solved:
            current.ended_at_ms, current.outcome = now, "solved"
        elif now - current.started_at_ms >= TRIAL_CAP_MS:
            current.ended_at_ms, current.outcome = now, "timeout"
        else:
            problem = get_problem(current.problem_id)
            return (problem, current) if problem else None
    steps = plan(user_id, exp.id, pairs)
    if len(done) >= len(steps):
        return None
    condition, pid = steps[len(done)]
    trial = models.AnchorTrial(
        experiment_id=exp.id, user_id=user_id, session_id=session_id, position=len(done),
        problem_id=pid, condition=condition, started_at_ms=now,
    )
    db.add(trial)
    problem = get_problem(pid)
    return (problem, trial) if problem else None


# --- validity analysis -----------------------------------------------------

def _auc(pos: list[float], neg: list[float]) -> float | None:
    """P(a random hard trial scores above a random easy one); ties count half."""
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def _paired(diffs: list[float]) -> dict[str, Any]:
    n = len(diffs)
    if n == 0:
        return {"n": 0, "mean_diff": None, "dz": None, "p_value": None, "share_hard_higher": None}
    mean = sum(diffs) / n
    sd = math.sqrt(sum((d - mean) ** 2 for d in diffs) / (n - 1)) if n > 1 else 0.0
    p = None
    if n > 1 and sd > 0:
        from scipy.stats import ttest_1samp
        p = round(float(ttest_1samp(diffs, 0.0).pvalue), 4)
    return {
        "n": n,
        "mean_diff": round(mean, 3),
        "dz": round(mean / sd, 3) if sd > 0 else None,
        "p_value": p,
        "share_hard_higher": round(sum(d > 0 for d in diffs) / n, 3),
    }


def validity(db: Session, experiment_id: str, predict=None) -> dict[str, Any]:
    """Does estimated load (and self-report) separate hard from easy trials?

    For each trial: the mean estimated load while the learner was active
    during it, and the mean Paas rating of probes that appeared during it (or
    within 15 s after, which catches the after-problem prompt). Per person,
    hard minus easy is averaged; ``dz`` is the paired effect size and
    ``auc`` pools trials across people.
    """
    from .features import SessionWindows
    from .labels import normalize
    from .load_features import LoadFeatures
    from .research import STEP_MS

    if predict is None:
        from .ml_inference import predict_load as predict
    T, P = models.AnchorTrial, models.EffortProbe
    rows = list(db.execute(select(T).where(T.experiment_id == experiment_id).order_by(T.session_id)).scalars())
    sids = {t.session_id for t in rows}
    probes = list(db.execute(
        select(P).where(P.session_id.in_(sids), P.rating_1_9.is_not(None))
    ).scalars()) if sids else []

    lf = LoadFeatures(db)
    owner = {t.session_id: t.user_id for t in rows}
    windows: dict[str, list[tuple[int, float]]] = {}
    for sid in sids:
        w = SessionWindows(db, sid)
        def featurize(w, t, uid=owner[sid]):
            return lf.from_windows(w, uid, t)
        windows[sid] = [(ts, score) for ts, score in _timed_samples(w, STEP_MS, predict, featurize)]

    per_user: dict[str, dict[str, dict[str, list[float]]]] = {}
    trial_load: dict[str, list[float]] = {"easy": [], "hard": []}
    for t in rows:
        end = t.ended_at_ms if t.ended_at_ms is not None else t.started_at_ms + TRIAL_CAP_MS
        loads = [s for ts, s in windows.get(t.session_id, []) if t.started_at_ms < ts <= end]
        efforts = [normalize(p.rating_1_9, 9) for p in probes
                   if p.session_id == t.session_id and p.rating_1_9 is not None
                   and t.started_at_ms <= p.ts_ms <= end + 15_000]
        u = per_user.setdefault(t.user_id, {"easy": {"load": [], "effort": []}, "hard": {"load": [], "effort": []}})
        if loads:
            m = sum(loads) / len(loads)
            u[t.condition]["load"].append(m)
            trial_load[t.condition].append(m)
        u[t.condition]["effort"].extend(efforts)

    def diffs(key: str) -> list[float]:
        out = []
        for u in per_user.values():
            e, h = u["easy"][key], u["hard"][key]
            if e and h:
                out.append(sum(h) / len(h) - sum(e) / len(e))
        return out

    auc = _auc(trial_load["hard"], trial_load["easy"])
    return {
        "participants": len(per_user),
        "trials": {c: sum(1 for t in rows if t.condition == c) for c in ("easy", "hard")},
        "timeouts": sum(1 for t in rows if t.outcome == "timeout"),
        "load": {**_paired(diffs("load")), "auc": None if auc is None else round(auc, 3)},
        "self_report": _paired(diffs("effort")),
    }


def _timed_samples(windows, step_ms: int, predict, featurize=None) -> list[tuple[int, float]]:
    """(time, load score) every step while active, as research._session_samples but with times."""
    from bisect import bisect_right

    from .features import WINDOW_MS

    ts = windows._event_ts
    if not ts:
        return []
    out = []
    t = ts[0] + step_ms
    while t <= ts[-1] + step_ms:
        last = bisect_right(ts, t) - 1
        if last >= 0 and bisect_right(ts, t - WINDOW_MS) <= last:
            score, _, _, _ = predict(featurize(windows, t) if featurize else windows.features(t))
            out.append((t, float(score)))
        t += step_ms
    return out
