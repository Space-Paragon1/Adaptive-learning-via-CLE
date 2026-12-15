"""A/B experiments: per-user assignment, variant behaviour, exposure logging.

An experiment's ``config`` names its variants and what each one changes::

    {"variants": {
        "control":  {"sequencing": "fixed", "show_load": false},
        "adaptive": {"sequencing": "ml",    "show_load": true, "weight": 1}}}

* ``sequencing``: how the next problem is chosen. ``fixed`` ignores load and
  works through the difficulty levels in order; ``heuristic`` adapts to the
  rule-based load estimate; ``ml`` adapts to the model's estimate (falling back
  to the heuristic when no model is trained).
* ``policy``: how instructional moves (worked example, Parsons, hint, harder...)
  are chosen (app/policy.py): ``rules`` (default), ``bandit`` (Thompson sampling
  within the rules' moves, propensities logged) or ``off`` (always continue).
* ``tutor``: ``llm`` turns on the Claude hint assistant (app/llm_tutor.py), when
  the server also has ``LLM_TUTOR_ENABLED``; ``off`` (default) does not.
* ``show_load``: whether the learner sees the load gauge and its suggestions.
* ``weight``: relative allocation (default 1).

An optional top-level ``study`` block turns on the study flow (app/study.py):
pre-test, learning phase, post-test, SUS, and an optional retention test::

    {"variants": {...}, "study": {"learning_minutes": 20, "retention_days": 7, "anchor_pairs": 2}}

Assignment is per **user** and permanent for the experiment, made the first
time the user starts a session while the experiment is active. Within each
stratum, the next user goes to the variant furthest below its weighted share
(minimisation), ties broken at random, so arms stay balanced even in a small
pilot. In a study the stratum is the pre-test score band (low or high), so
prior knowledge is balanced across arms; otherwise everyone is in the
``no_pretest`` stratum.

Every time a variant actually changes what a learner gets, an exposure row is
written (``session`` when a session starts with the variant's UI settings,
``sequencing`` for each next-problem decision, ``policy`` for each instructional
move, ``tutor`` for each LLM tutor reply), so analyses can use
exposure rather than assignment alone.
"""
from __future__ import annotations

import logging
import secrets
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models
from .timestamps import now_ms

logger = logging.getLogger(__name__)

Sequencing = Literal["fixed", "heuristic", "ml"]
Policy = Literal["rules", "bandit", "off"]
Tutor = Literal["off", "llm"]
VariantName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
NO_PRETEST = "no_pretest"


class VariantConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequencing: Sequencing = "ml"
    # Instructional moves (app/policy.py): load x mastery rules, a Thompson bandit
    # bounded by the rules, or none ("continue" always).
    policy: Policy = "rules"
    show_load: bool = True
    # The LLM hint assistant (app/llm_tutor.py).
    tutor: Tutor = "off"
    weight: Annotated[int, Field(ge=1, le=10)] = 1


class StudyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Minimum time between finishing the pre-test and ending the learning phase.
    learning_minutes: Annotated[int, Field(ge=0, le=180)] = 20
    # Days after the SUS before the delayed retention test opens; None: no retention test.
    retention_days: Annotated[int, Field(ge=1, le=90)] | None = None
    # Objective anchor (app/anchor.py): easy/hard problem pairs at the start of learning; 0 = off.
    anchor_pairs: Annotated[int, Field(ge=0, le=3)] = 0


class ExperimentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variants: Annotated[dict[VariantName, VariantConfig], Field(min_length=2, max_length=6)]
    study: StudyConfig | None = None


# What a learner gets when no experiment is running.
DEFAULT_VARIANT = VariantConfig()


def parse_config(config: dict) -> ExperimentConfig | None:
    try:
        return ExperimentConfig.model_validate(config)
    except ValidationError:
        return None


def choose_variant(counts: dict[str, int], weights: dict[str, int], rng=None) -> str:
    """The variant furthest below its weighted share; ties broken at random."""
    rng = rng or secrets.SystemRandom()
    score = {v: counts.get(v, 0) / w for v, w in weights.items()}
    low = min(score.values())
    return rng.choice(sorted(v for v, s in score.items() if s == low))


def stratum_for(db: Session, user: models.User, exp: models.Experiment, cfg: ExperimentConfig) -> str:
    """The user's randomisation stratum: their pre-test band in a study."""
    if cfg.study is None:
        return NO_PRETEST
    T = models.StudyStep
    pre = db.execute(
        select(T).where(T.experiment_id == exp.id, T.user_id == user.id, T.step == "pretest")
    ).scalar_one_or_none()
    if pre is None or pre.score is None or not pre.max_score:
        return NO_PRETEST
    return "pretest_high" if pre.score > pre.max_score / 2 else "pretest_low"


def active_experiment(db: Session) -> tuple[models.Experiment, ExperimentConfig] | None:
    """The most recently created active experiment with a valid config."""
    rows = db.execute(
        select(models.Experiment).where(models.Experiment.active.is_(True))
        .order_by(models.Experiment.created_at.desc())
    ).scalars().all()
    for exp in rows:
        cfg = parse_config(exp.config or {})
        if cfg:
            return exp, cfg
        logger.warning("experiment %s is active but its config is invalid; ignored", exp.id)
    return None


def assignment_for(db: Session, user: models.User) -> tuple[models.ExperimentAssignment, VariantConfig] | None:
    """The user's assignment in the active experiment, creating it on first use."""
    found = active_experiment(db)
    if not found:
        return None
    exp, cfg = found
    A = models.ExperimentAssignment
    a = db.execute(select(A).where(A.experiment_id == exp.id, A.user_id == user.id)).scalar_one_or_none()
    if a is None:
        stratum = stratum_for(db, user, exp, cfg)
        counts: dict[str, int] = {v: n for v, n in db.execute(
            select(A.variant, func.count(A.id))
            .where(A.experiment_id == exp.id, A.stratum == stratum)
            .group_by(A.variant)
        ).all()}
        variant = choose_variant(counts, {v: c.weight for v, c in cfg.variants.items()})
        a = A(experiment_id=exp.id, user_id=user.id, variant=variant, stratum=stratum, assigned_at_ms=now_ms())
        try:
            with db.begin_nested():
                db.add(a)
        except IntegrityError:
            # Another request assigned this user first: use that.
            a = db.execute(select(A).where(A.experiment_id == exp.id, A.user_id == user.id)).scalar_one()
    variant_cfg = cfg.variants.get(a.variant)
    if variant_cfg is None:  # the config changed after assignment
        return None
    return a, variant_cfg


def variant_for_session(db: Session, session_id: str) -> tuple[models.ExperimentAssignment, VariantConfig] | None:
    s = db.get(models.Session, session_id)
    user = db.get(models.User, s.user_id) if s and s.user_id else None
    return assignment_for(db, user) if user else None


def log_exposure(db: Session, a: models.ExperimentAssignment, surface: str, session_id: str | None) -> None:
    db.add(models.ExperimentExposure(
        experiment_id=a.experiment_id, user_id=a.user_id, session_id=session_id,
        variant=a.variant, surface=surface, ts_ms=now_ms(),
    ))
