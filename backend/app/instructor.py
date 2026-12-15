"""Class-level load hotspots for instructors.

Which items overload many learners, so an instructor can fix the item itself
("problem 14 overloads 60% of students") rather than one learner at a time.

Only aggregates leave this module, and only for items at least ``min_learners``
learners worked on (k-anonymity): an instructor never sees one learner's data.

Load is sampled every ``research.STEP_MS`` while a learner was active and
credited to the item they were on (``research._session_samples``). A learner
counts as *overloaded* on an item when at least ``OVERLOAD_SHARE`` of their
samples on it were HIGH, over at least ``MIN_SAMPLES`` samples.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .features import SessionWindows
from .problems import get_problem
from .research import STEP_MS, _session_samples

K_MIN = 5
OVERLOAD_SHARE = 0.5
MIN_SAMPLES = 2

# Thresholds for the plain-language reasons.
OVERLOAD_FLAG = 0.4
SOLVE_FLAG = 0.5
ATTEMPTS_FLAG = 4
HINT_FLAG = 0.6
ERROR_FLAG = 0.4


def _pct(x: float) -> str:
    return f"{round(100 * x)}%"


def _reasons(p: dict[str, Any]) -> list[dict[str, str]]:
    """Why an item is a hotspot, with a suggestion for each reason."""
    out = []
    if p["overload_rate"] is not None and p["overload_rate"] >= OVERLOAD_FLAG:
        out.append({"code": "overload",
                    "text": f"{_pct(p['overload_rate'])} of learners were overloaded on it",
                    "suggest": "Split it into smaller steps, or offer a worked or faded version first."})
    if p["solve_rate"] is not None and p["solve_rate"] < SOLVE_FLAG:
        out.append({"code": "unsolved", "text": f"only {_pct(p['solve_rate'])} of learners solved it",
                    "suggest": "Check the prompt and tests for ambiguity; place an easier item before it."})
    if p["median_attempts"] is not None and p["median_attempts"] >= ATTEMPTS_FLAG:
        out.append({"code": "attempts", "text": f"learners needed a median of {p['median_attempts']:g} submissions",
                    "suggest": "Look at the most common failing test; it may be testing something not taught."})
    if p["hint_rate"] >= HINT_FLAG:
        out.append({"code": "hints", "text": f"{_pct(p['hint_rate'])} of learners opened a hint",
                    "suggest": "Fold the first hint into the item text or teach it beforehand."})
    top = p["top_error"]
    if top and top["share"] >= ERROR_FLAG:
        out.append({"code": "error", "text": f"{_pct(top['share'])} of errors were {top['type']}",
                    "suggest": f"Add a note or a Parsons version targeting {top['type']}."})
    return out


def _median(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 2) if xs else None


def hotspots(db: Session, days: int | None = 90, min_learners: int = K_MIN,
             step_ms: int = STEP_MS, max_sessions: int = 2000) -> dict[str, Any]:
    """Per-item class aggregates, worst first. Items with < ``min_learners`` learners are withheld."""
    from .load_features import LoadFeatures
    from .ml_inference import predict_load

    S, U = models.Session, models.User
    q = (select(S.id, S.user_id).join(U, U.id == S.user_id).where(U.role == "student")
         .order_by(S.created_at.desc()).limit(max_sessions))
    if days:
        q = q.where(S.created_at >= datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days))
    sessions = db.execute(q).all()
    owner = {sid: uid for sid, uid in sessions}
    sids = list(owner)

    # (problem, learner) -> [samples, highs]
    load: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    lf = LoadFeatures(db)
    for sid, uid in sessions:
        def featurize(w, t, uid=uid):
            return lf.from_windows(w, uid, t)
        for pid, _score, label in _session_samples(SessionWindows(db, sid), step_ms, predict_load, featurize):
            cell = load[(pid, uid)]
            cell[0] += 1
            cell[1] += label == "HIGH"

    learners: dict[str, set[str]] = defaultdict(set)
    for pid, uid in load:
        learners[pid].add(uid)

    # Submissions: attempts and whether each learner ever solved it.
    attempts: dict[tuple[str, str], int] = defaultdict(int)
    solved: set[tuple[str, str]] = set()
    hinted: set[tuple[str, str]] = set()
    errors: dict[str, Counter] = defaultdict(Counter)
    item_types: dict[str, Counter] = defaultdict(Counter)
    if sids:
        Sub = models.Submission
        for sid, pid, correct in db.execute(
                select(Sub.session_id, Sub.problem_id, Sub.correct).where(Sub.session_id.in_(sids))):
            key = (pid, owner[sid])
            attempts[key] += 1
            if correct:
                solved.add(key)
            learners[pid].add(owner[sid])
        E = models.Event
        for sid, name, payload in db.execute(
                select(E.session_id, E.name, E.payload)
                .where(E.session_id.in_(sids), E.name.in_(("hint_open", "compile_error", "runtime_error")))):
            payload = payload or {}
            pid = payload.get("problem_id")
            if not pid:
                continue
            if name == "hint_open":
                hinted.add((pid, owner[sid]))
            else:
                errors[pid][payload.get("error_type") or ("Timeout" if payload.get("timeout") else "Error")] += 1
        P = models.ItemPresentation
        for pid, itype in db.execute(
                select(P.problem_id, P.item_type).where(P.session_id.in_(sids))):
            item_types[pid][itype] += 1

    problems, withheld = [], 0
    for pid, who in learners.items():
        n = len(who)
        if n < min_learners:
            withheld += 1
            continue
        sampled = [load[(pid, u)] for u in who if load.get((pid, u), [0])[0] >= MIN_SAMPLES]
        over = sum(h / s >= OVERLOAD_SHARE for s, h in sampled)
        tried = [u for u in who if attempts.get((pid, u))]
        err = errors.get(pid)
        top = None
        if err:
            etype, cnt = err.most_common(1)[0]
            top = {"type": etype, "count": cnt, "share": round(cnt / sum(err.values()), 3)}
        meta = get_problem(pid) or {}
        p = {
            "problem_id": pid,
            "title": meta.get("title", pid),
            "skill": meta.get("category"),
            "difficulty": meta.get("difficulty"),
            "learners": n,
            "overload_rate": round(over / len(sampled), 3) if sampled else None,
            "high_share": (round(sum(h for _, h in sampled) / sum(s for s, _ in sampled), 3)
                           if sampled else None),
            "solve_rate": round(sum((pid, u) in solved for u in tried) / len(tried), 3) if tried else None,
            "median_attempts": _median([attempts[(pid, u)] for u in tried]),
            "hint_rate": round(sum((pid, u) in hinted for u in who) / n, 3),
            "median_minutes": _median([load[(pid, u)][0] * step_ms / 60_000 for u in who
                                       if load.get((pid, u), [0])[0]]),
            "top_error": top,
            "item_types": dict(item_types.get(pid, {})),
        }
        p["reasons"] = _reasons(p)
        problems.append(p)

    problems.sort(key=lambda p: (-(p["overload_rate"] or 0), -len(p["reasons"]),
                                 p["solve_rate"] if p["solve_rate"] is not None else 1, p["title"]))
    return {
        "min_learners": min_learners,
        "days": days,
        "sessions": len(sessions),
        "withheld_items": withheld,
        "thresholds": {"overload_share": OVERLOAD_SHARE, "min_samples": MIN_SAMPLES,
                       "step_s": step_ms / 1000},
        "problems": problems,
    }
