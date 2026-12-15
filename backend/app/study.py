"""The study flow: consent → pre-test → learning → NASA-TLX → post-test → SUS → (retention).

A study runs when the active experiment's config has a ``study`` block
(app/experiments.py). Every consenting user then goes through the steps in
order, and the server enforces it: tutoring sessions can only start during
the learning phase, and each step can be completed once.

* **pretest / posttest / retention**: fixed code-tracing tests in isomorphic
  forms (app/study_instruments.py). Pre and post forms are counterbalanced
  per participant; the retention test uses form C.
* **learning**: the tutor, for at least ``learning_minutes`` after the
  pre-test. The learner ends it themselves.
* **tlx**: raw NASA-TLX about the learning phase, right after it ends.
* **sus**: the System Usability Scale.
* **retention** (optional): opens ``retention_days`` after the SUS.

The learner is never told which answers were right, so taking a test doesn't
teach the material it measures.
"""
from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .experiments import ExperimentConfig, StudyConfig, active_experiment, parse_config
from .study_instruments import ASSESSMENT_FORMS, ASSESSMENT_MAX, normalized_change
from .timestamps import now_ms

STEPS = ("pretest", "learning", "tlx", "posttest", "sus", "retention")
TESTS = ("pretest", "posttest", "retention")
DAY_MS = 86_400_000


def study_experiment(db: Session) -> tuple[models.Experiment, ExperimentConfig, StudyConfig] | None:
    """The active experiment, if it runs the study flow."""
    found = active_experiment(db)
    if not found or found[1].study is None:
        return None
    return found[0], found[1], found[1].study


def forms_for(user_id: str, experiment_id: str) -> dict[str, str]:
    """Counterbalanced test forms: about half the participants get A then B, the rest B then A."""
    first = hashlib.sha256(f"{experiment_id}:{user_id}".encode()).digest()[0] % 2 == 0
    return {"pretest": "A" if first else "B", "posttest": "B" if first else "A", "retention": "C"}


def steps_done(db: Session, experiment_id: str, user_id: str) -> dict[str, models.StudyStep]:
    T = models.StudyStep
    rows = db.execute(select(T).where(T.experiment_id == experiment_id, T.user_id == user_id)).scalars()
    return {r.step: r for r in rows}


def stage_of(cfg: StudyConfig, done: dict[str, models.StudyStep], now: int) -> str:
    """The step the user is on, or ``retention_wait`` / ``done``."""
    for step in ("pretest", "learning", "tlx", "posttest", "sus"):
        if step not in done:
            return step
    if cfg.retention_days is None:
        return "done"
    if "retention" in done:
        return "done"
    if now < done["sus"].ts_ms + cfg.retention_days * DAY_MS:
        return "retention_wait"
    return "retention"


def state(db: Session, user: models.User) -> dict[str, Any]:
    """What the client needs to show the right screen."""
    found = study_experiment(db)
    if not found:
        return {"enabled": False, "stage": None}
    exp, _, cfg = found
    done = steps_done(db, exp.id, user.id)
    now = now_ms()
    pre = done.get("pretest")
    sus = done.get("sus")
    return {
        "enabled": True,
        "stage": stage_of(cfg, done, now),
        "learning_minutes": cfg.learning_minutes,
        # When "Finish learning" becomes available (server time, ms).
        "learning_ends_at_ms": pre.ts_ms + cfg.learning_minutes * 60_000 if pre else None,
        "retention_opens_at_ms": (
            sus.ts_ms + cfg.retention_days * DAY_MS if sus and cfg.retention_days is not None else None
        ),
        "server_now_ms": now,
    }


def record(db: Session, exp_id: str, user_id: str, step: str, **fields: Any) -> models.StudyStep:
    row = models.StudyStep(experiment_id=exp_id, user_id=user_id, step=step, ts_ms=now_ms(), **fields)
    db.add(row)
    return row


def _mean(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 3) if xs else None


def _ci95(xs: list[float]) -> list[float] | None:
    """t-based 95% confidence interval of the mean; None below two values."""
    if len(xs) < 2:
        return None
    from scipy.stats import t

    m = sum(xs) / len(xs)
    sd = (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5
    half = float(t.ppf(0.975, len(xs) - 1)) * sd / len(xs) ** 0.5
    return [round(m - half, 3), round(m + half, 3)]


def outcomes(db: Session, experiment_id: str) -> dict[str, dict[str, Any]]:
    """Per-variant learning outcomes of a study (3 queries).

    Scores are fractions of the test maximum. ``normalized_gain`` is the mean
    normalized change from pre- to post-test (Marx & Cummings, 2007) over
    participants for whom it is defined.
    """
    A, T = models.ExperimentAssignment, models.StudyStep
    variant_of = {u: v for u, v in db.execute(
        select(A.user_id, A.variant).where(A.experiment_id == experiment_id, A.user_id.is_not(None))
    ).all()}
    by_user: dict[str, dict[str, models.StudyStep]] = {}
    for row in db.execute(select(T).where(T.experiment_id == experiment_id)).scalars():
        by_user.setdefault(row.user_id, {})[row.step] = row

    exp = db.get(models.Experiment, experiment_id)
    cfg = parse_config(exp.config or {}) if exp else None
    arms = set(variant_of.values()) | set(cfg.variants if cfg else ())
    collected: dict[str, dict[str, list[float]]] = {
        v: {"pretest": [], "posttest": [], "retention": [], "gain": [], "sus": [], "tlx": []} for v in arms
    }
    for user_id, steps in by_user.items():
        v = variant_of.get(user_id)
        if v is None:  # took the pre-test but never started learning
            continue
        c = collected[v]
        for test in TESTS:
            s = steps.get(test)
            if s is not None and s.score is not None and s.max_score:
                c[test].append(s.score / s.max_score)
        pre, post = steps.get("pretest"), steps.get("posttest")
        if pre and post and pre.score is not None and post.score is not None:
            g = normalized_change(pre.score, post.score, pre.max_score or ASSESSMENT_MAX)
            if g is not None:
                c["gain"].append(g)
        for survey in ("sus", "tlx"):
            answered = steps.get(survey)
            if answered is not None and answered.score is not None:
                c[survey].append(answered.score)

    return {
        v: {
            "pretest_n": len(c["pretest"]), "pretest_mean": _mean(c["pretest"]),
            "posttest_n": len(c["posttest"]), "posttest_mean": _mean(c["posttest"]),
            "normalized_gain_n": len(c["gain"]), "normalized_gain_mean": _mean(c["gain"]),
            "normalized_gain_ci95": _ci95(c["gain"]),
            "sus_n": len(c["sus"]), "sus_mean": _mean(c["sus"]),
            "tlx_n": len(c["tlx"]), "tlx_mean": _mean(c["tlx"]),
            "retention_n": len(c["retention"]), "retention_mean": _mean(c["retention"]),
        }
        for v, c in collected.items()
    }


def pseudonym(experiment_id: str, user_id: str) -> str:
    """A participant code that is stable within an experiment and unlinkable across them."""
    return hashlib.sha256(f"{experiment_id}:{user_id}".encode()).hexdigest()[:12]


PARTICIPANT_COLUMNS = (
    ["participant", "variant", "stratum"]
    + [f"{t}_{f}" for t in TESTS for f in ("form", "score")]
    + ["normalized_gain", "sus", "tlx", "learning_minutes", "submissions", "correct_submissions"]
    + [f"{t}_q{i}" for t in TESTS for i in range(1, ASSESSMENT_MAX + 1)]
)


def participant_rows(db: Session, experiment_id: str) -> list[dict[str, Any]]:
    """One de-identified row per assigned participant, for the preregistered analysis
    (analysis/primary.py) and the pilot's instrument check (analysis/pilot.py).

    No user id, email or code: ``participant`` is a per-experiment pseudonym. Scores are
    fractions of the test maximum; ``<test>_q<i>`` is 1/0 for item i (items are
    isomorphic by position across forms), empty when the test wasn't taken.
    """
    A, T = models.ExperimentAssignment, models.StudyStep
    assigned = db.execute(
        select(A.user_id, A.variant, A.stratum).where(A.experiment_id == experiment_id, A.user_id.is_not(None))
        .order_by(A.id)
    ).all()
    steps: dict[str, dict[str, models.StudyStep]] = {}
    for row in db.execute(select(T).where(T.experiment_id == experiment_id)).scalars():
        steps.setdefault(row.user_id, {})[row.step] = row
    S, Sub = models.Session, models.Submission
    subs: dict[str, list[bool]] = {}
    users = [u for u, _, _ in assigned]
    for uid, correct in db.execute(
        select(S.user_id, Sub.correct).join(Sub, Sub.session_id == S.id).where(S.user_id.in_(users))
    ).all():
        subs.setdefault(uid, []).append(bool(correct))

    rows = []
    for uid, variant, stratum in assigned:
        st = steps.get(uid, {})
        r: dict[str, Any] = {c: None for c in PARTICIPANT_COLUMNS}
        r.update(participant=pseudonym(experiment_id, uid), variant=variant, stratum=stratum)
        for test in TESTS:
            s = st.get(test)
            if s is None or s.score is None:
                continue
            r[f"{test}_form"] = s.form
            r[f"{test}_score"] = round(s.score / (s.max_score or ASSESSMENT_MAX), 4)
            answers = s.answers if isinstance(s.answers, dict) else {}
            for i, item in enumerate(ASSESSMENT_FORMS.get(s.form or "", []), start=1):
                r[f"{test}_q{i}"] = int(answers.get(item["id"]) == item["answer"])
        pre, post = st.get("pretest"), st.get("posttest")
        if pre and post and pre.score is not None and post.score is not None:
            r["normalized_gain"] = normalized_change(pre.score, post.score, pre.max_score or ASSESSMENT_MAX)
        for survey in ("sus", "tlx"):
            if st.get(survey) is not None:
                r[survey] = st[survey].score
        if pre and st.get("learning"):
            r["learning_minutes"] = round((st["learning"].ts_ms - pre.ts_ms) / 60000, 2)
        mine = subs.get(uid, [])
        r["submissions"], r["correct_submissions"] = len(mine), sum(mine)
        rows.append(r)
    return rows
