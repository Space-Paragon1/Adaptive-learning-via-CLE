from typing import Any

from sqlalchemy import and_, case, delete, func, or_, select, union_all
from sqlalchemy.orm import Session

from . import models
from .event_schema import EventRejected, validate_event
from .timestamps import ClockCorrection

# Self-reported effort on 0..1 from both scales (see app/labels.py), as a subquery.
_efforts = union_all(
    select(models.EffortLabel.session_id.label("session_id"),
           ((models.EffortLabel.rating_1_7 - 1) / 6.0).label("effort")),
    select(models.EffortProbe.session_id, (models.EffortProbe.rating_1_9 - 1) / 8.0)
    .where(models.EffortProbe.rating_1_9.is_not(None)),
).subquery()

def upsert_session(
    db: Session, session_id: str, consent_telemetry: bool, consent_webcam: bool, user_id: str | None = None,
    webcam_on_device: bool = False,
):
    # On-device mode never uploads webcam features, whatever else was asked for.
    consent_webcam = consent_webcam and not webcam_on_device
    s = db.get(models.Session, session_id)
    if s:
        s.consent_telemetry = consent_telemetry
        s.consent_webcam = consent_webcam
        s.webcam_on_device = webcam_on_device
        if user_id:
            s.user_id = user_id
        return s
    s = models.Session(
        id=session_id, consent_telemetry=consent_telemetry, consent_webcam=consent_webcam, user_id=user_id,
        webcam_on_device=webcam_on_device,
    )
    db.add(s)
    return s


def add_events(
    db: Session, session_id: str, events: list[dict], clock: ClockCorrection, schema_version: int = 1,
) -> tuple[int, list[dict]]:
    """Validate and store events in server time.

    Returns (kept, rejected), where rejected lists ``{"index", "reason"}`` for
    each event dropped by the schema or the timestamp checks.
    """
    kept = 0
    rejected: list[dict] = []
    for i, e in enumerate(events):
        try:
            payload = validate_event(e["name"], e.get("payload") or {}, schema_version)
        except EventRejected as err:
            rejected.append({"index": i, "reason": str(err)})
            continue
        ts = clock.correct(e["ts_ms"])
        if ts is None:
            rejected.append({"index": i, "reason": "timestamp out of range"})
            continue
        db.add(models.Event(
            session_id=session_id, ts_ms=ts, client_ts_ms=e["ts_ms"], received_at_ms=clock.received_at_ms,
            name=e["name"], payload=payload, schema_version=schema_version,
        ))
        kept += 1
    return kept, rejected


def add_webcam_features(db: Session, session_id: str, feats: list[dict], clock: ClockCorrection) -> int:
    kept = 0
    for f in feats:
        ts = clock.correct(f["ts_ms"])
        if ts is None:
            continue
        values = {k: v for k, v in f.items() if k != "ts_ms"}
        db.add(models.WebcamFeature(
            session_id=session_id, ts_ms=ts, client_ts_ms=f["ts_ms"], received_at_ms=clock.received_at_ms, **values,
        ))
        kept += 1
    return kept


def add_effort_label(db: Session, session_id: str, ts_ms: int, rating_1_7: int, clock: ClockCorrection) -> bool:
    ts = clock.correct(ts_ms)
    if ts is None:
        return False
    db.add(models.EffortLabel(
        session_id=session_id, ts_ms=ts, client_ts_ms=ts_ms, received_at_ms=clock.received_at_ms, rating_1_7=rating_1_7,
    ))
    return True


def add_effort_probe(db: Session, payload, clock: ClockCorrection) -> bool:
    ts = clock.correct(payload.prompted_at_ms)
    if ts is None:
        return False
    db.add(models.EffortProbe(
        session_id=payload.session_id, ts_ms=ts, client_ts_ms=payload.prompted_at_ms,
        received_at_ms=clock.received_at_ms, rating_1_9=payload.rating_1_9, trigger=payload.trigger,
        window_ms=payload.window_ms, problem_id=payload.problem_id, response_ms=payload.response_ms,
    ))
    return True


# --- Auth ---

def create_user(db: Session, email: str, display_name: str, password_hash: str) -> models.User:
    user = models.User(email=email, display_name=display_name, password_hash=password_hash)
    db.add(user)
    return user


def get_user_by_email(db: Session, email: str) -> models.User | None:
    return db.execute(select(models.User).where(models.User.email == email)).scalar_one_or_none()


# --- Submissions ---

def add_submission(
    db: Session,
    session_id: str,
    problem_id: str,
    code: str,
    correct: bool,
    tests_passed: int,
    tests_total: int,
    hidden_passed: int = 0,
    hidden_total: int = 0,
    problem_version: int | None = None,
    item_type: str = "full",
) -> models.Submission:
    sub = models.Submission(
        session_id=session_id, problem_id=problem_id, code=code,
        correct=correct, tests_passed=tests_passed, tests_total=tests_total,
        hidden_passed=hidden_passed, hidden_total=hidden_total, problem_version=problem_version,
        item_type=item_type,
    )
    db.add(sub)
    return sub


def get_session_submissions(db: Session, session_id: str) -> list[models.Submission]:
    return list(db.execute(select(models.Submission).where(models.Submission.session_id == session_id)).scalars())


def get_solved_problem_ids(db: Session, session_id: str) -> set[str]:
    rows = db.execute(
        select(models.Submission.problem_id).where(
            models.Submission.session_id == session_id,
            models.Submission.correct == True,
        )
    ).scalars().all()
    return set(rows)


def get_last_solved_difficulty(db: Session, session_id: str) -> int | None:
    """Difficulty of the most recently solved problem in this session, if any."""
    from .problems import get_problem

    pid = db.execute(
        select(models.Submission.problem_id)
        .where(models.Submission.session_id == session_id, models.Submission.correct == True)  # noqa: E712
        .order_by(models.Submission.submitted_at.desc(), models.Submission.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    problem = get_problem(pid) if pid else None
    return problem["difficulty"] if problem else None


def get_user_solved_problem_ids(db: Session, user_id: str) -> list[str]:
    """Return all problem IDs correctly solved by a user across all their sessions."""
    rows = db.execute(
        select(models.Submission.problem_id)
        .join(models.Session, models.Submission.session_id == models.Session.id)
        .where(
            models.Session.user_id == user_id,
            models.Submission.correct == True,
        )
        .distinct()
    ).scalars().all()
    return list(rows)


# --- Experiments ---

def create_experiment(db: Session, name: str, config: dict) -> models.Experiment:
    exp = models.Experiment(name=name, config=config)
    db.add(exp)
    return exp


# --- Analytics ---

def get_all_sessions_summary(db: Session, limit: int = 100, offset: int = 0) -> list[dict]:
    """One row per session with counts; a single query regardless of page size."""
    ev = (
        select(models.Event.session_id, func.count().label("n"))
        .group_by(models.Event.session_id)
        .subquery()
    )
    sub = (
        select(
            models.Submission.session_id,
            func.count().label("n"),
            func.sum(case((models.Submission.correct.is_(True), 1), else_=0)).label("solved"),
        )
        .group_by(models.Submission.session_id)
        .subquery()
    )
    lbl = (
        select(_efforts.c.session_id, func.avg(_efforts.c.effort).label("mean"))
        .group_by(_efforts.c.session_id)
        .subquery()
    )
    rows = db.execute(
        select(models.Session, models.User.email, ev.c.n, sub.c.n, sub.c.solved, lbl.c.mean)
        .outerjoin(models.User, models.Session.user_id == models.User.id)
        .outerjoin(ev, ev.c.session_id == models.Session.id)
        .outerjoin(sub, sub.c.session_id == models.Session.id)
        .outerjoin(lbl, lbl.c.session_id == models.Session.id)
        .order_by(models.Session.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return [
        {
            "session_id": s.id,
            "user_email": email,
            "created_at": s.created_at.isoformat(),
            "event_count": n_events or 0,
            # Effort rating 1-7 normalized to a 0-1 load score
            "mean_load": round(float(mean), 3) if mean is not None else None,
            "problems_attempted": n_subs or 0,
            "problems_solved": int(solved or 0),
        }
        for s, email, n_events, n_subs, solved, mean in rows
    ]


def variant_submission_stats(db: Session, experiment_id: str | None = None) -> dict:
    """Per-variant participant, session, exposure and submission counts (constant queries).

    Per-user assignments cover all of the user's sessions; legacy per-session
    assignments cover just their session.
    """
    A, S, Sess, X = models.ExperimentAssignment, models.Submission, models.Session, models.ExperimentExposure
    filt = [A.experiment_id == experiment_id] if experiment_id else []
    covers = or_(
        and_(A.user_id.is_not(None), Sess.user_id == A.user_id),
        and_(A.user_id.is_(None), Sess.id == A.session_id),
    )

    participants = db.execute(select(A.variant, func.count(A.id)).where(*filt).group_by(A.variant)).all()
    sessions: dict[str, int] = {v: n for v, n in db.execute(
        select(A.variant, func.count(func.distinct(Sess.id))).join(Sess, covers).where(*filt).group_by(A.variant)
    ).all()}
    subs = db.execute(
        select(A.variant, func.count(S.id), func.sum(case((S.correct.is_(True), 1), else_=0)))
        .join(Sess, covers)
        .join(S, S.session_id == Sess.id)
        .where(*filt)
        .group_by(A.variant)
    ).all()
    xfilt = [X.experiment_id == experiment_id] if experiment_id else []
    exposures: dict[str, int] = {
        v: n for v, n in db.execute(select(X.variant, func.count(X.id)).where(*xfilt).group_by(X.variant)).all()
    }

    variants: dict = {
        v: {"participants": n, "sessions": sessions.get(v, 0), "exposures": exposures.get(v, 0),
            "total_submissions": 0, "correct_submissions": 0, "completion_rate": 0.0}
        for v, n in participants
    }
    for v, total, correct in subs:
        variants[v]["total_submissions"] = total
        variants[v]["correct_submissions"] = int(correct or 0)
        variants[v]["completion_rate"] = round(int(correct or 0) / total, 3) if total else 0.0
    return variants


def get_aggregate_stats(db: Session) -> dict:
    avg_effort = db.execute(select(func.avg(_efforts.c.effort))).scalar()
    mean_load_score = round(float(avg_effort), 3) if avg_effort is not None else None
    return {
        "total_sessions": db.execute(select(func.count()).select_from(models.Session)).scalar(),
        "total_events": db.execute(select(func.count()).select_from(models.Event)).scalar(),
        "total_users": db.execute(select(func.count()).select_from(models.User)).scalar(),
        "mean_load_score": mean_load_score,
    }


# --- Consent and data rights ---


def latest_consent(db: Session, user_id: str) -> models.ConsentRecord | None:
    return db.execute(
        select(models.ConsentRecord)
        .where(models.ConsentRecord.user_id == user_id)
        .order_by(models.ConsentRecord.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def current_consent(db: Session, user_id: str) -> models.ConsentRecord | None:
    """The user's consent if it is for the current document and they agreed to take part."""
    from .consent import CONSENT_VERSION

    rec = latest_consent(db, user_id)
    if rec is None or rec.consent_version != CONSENT_VERSION or not rec.participate:
        return None
    return rec


def _user_session_ids(user_id: str):
    return select(models.Session.id).where(models.Session.user_id == user_id).scalar_subquery()


def delete_user_data(db: Session, user_id: str, include_account: bool = False) -> dict:
    """Delete everything recorded about a user's study sessions (bulk deletes, FK order).

    With ``include_account`` the user row and consent history go too.
    Returns row counts per table.
    """
    sids = _user_session_ids(user_id)
    counts = {}
    for model in (models.Event, models.WebcamFeature, models.EffortLabel, models.EffortProbe, models.Submission,
                  models.LoadPrediction, models.ItemPresentation, models.PolicyDecision, models.TutorResponse):
        counts[model.__tablename__] = db.execute(
            delete(model).where(model.session_id.in_(sids)).execution_options(synchronize_session=False)
        ).rowcount
    # Experiment rows: per-user ones, and legacy per-session ones.
    for xmodel in (models.ExperimentExposure, models.ExperimentAssignment):
        counts[xmodel.__tablename__] = db.execute(
            delete(xmodel).where(or_(xmodel.user_id == user_id, xmodel.session_id.in_(sids)))
            .execution_options(synchronize_session=False)
        ).rowcount
    counts["anchor_trials"] = db.execute(
        delete(models.AnchorTrial).where(models.AnchorTrial.user_id == user_id)
        .execution_options(synchronize_session=False)
    ).rowcount
    counts["skill_mastery"] = db.execute(
        delete(models.SkillMastery).where(models.SkillMastery.user_id == user_id)
        .execution_options(synchronize_session=False)
    ).rowcount
    counts["study_steps"] = db.execute(
        delete(models.StudyStep).where(models.StudyStep.user_id == user_id).execution_options(synchronize_session=False)
    ).rowcount
    counts["sessions"] = db.execute(
        delete(models.Session).where(models.Session.user_id == user_id).execution_options(synchronize_session=False)
    ).rowcount
    if include_account:
        counts["lti_identities"] = db.execute(
            delete(models.LtiIdentity).where(models.LtiIdentity.user_id == user_id)
            .execution_options(synchronize_session=False)
        ).rowcount
        counts["calibration_updates"] = db.execute(
            delete(models.CalibrationUpdate).where(models.CalibrationUpdate.user_id == user_id)
            .execution_options(synchronize_session=False)
        ).rowcount
        counts["consent_records"] = db.execute(
            delete(models.ConsentRecord).where(models.ConsentRecord.user_id == user_id)
            .execution_options(synchronize_session=False)
        ).rowcount
        counts["users"] = db.execute(
            delete(models.User).where(models.User.id == user_id).execution_options(synchronize_session=False)
        ).rowcount
    db.expire_all()
    return counts


def export_user_data(db: Session, user: models.User) -> dict:
    """Everything stored about ``user``, as JSON-ready dicts."""
    def row(obj) -> dict:
        out = {}
        for col in obj.__table__.columns:
            v = getattr(obj, col.name)
            out[col.name] = v.isoformat() if hasattr(v, "isoformat") else v
        return out

    sessions = db.execute(
        select(models.Session).where(models.Session.user_id == user.id).order_by(models.Session.created_at)
    ).scalars().all()
    by_session: dict[str, dict] = {s.id: {**row(s), "events": [], "webcam_features": [], "effort_labels": [],
                                          "effort_probes": [], "submissions": [], "load_predictions": [],
                                          "item_presentations": [], "policy_decisions": [],
                                          "tutor_responses": [],
                                          "experiment_assignment": None}
                                  for s in sessions}
    sids = _user_session_ids(user.id)
    per_session: list[tuple[Any, str]] = [
        (models.Event, "events"), (models.WebcamFeature, "webcam_features"),
        (models.EffortLabel, "effort_labels"), (models.EffortProbe, "effort_probes"),
        (models.Submission, "submissions"), (models.LoadPrediction, "load_predictions"),
        (models.ItemPresentation, "item_presentations"), (models.PolicyDecision, "policy_decisions"),
        (models.TutorResponse, "tutor_responses"),
    ]
    for model, key in per_session:
        for obj in db.execute(select(model).where(model.session_id.in_(sids)).order_by(model.id)).scalars():
            by_session[obj.session_id][key].append(row(obj))
    A, X = models.ExperimentAssignment, models.ExperimentExposure
    for a in db.execute(select(A).where(A.session_id.in_(sids), A.user_id.is_(None))).scalars():
        if a.session_id is not None:
            by_session[a.session_id]["experiment_assignment"] = row(a)
    assignments = db.execute(select(A).where(A.user_id == user.id).order_by(A.id)).scalars().all()
    exposures = db.execute(select(X).where(X.user_id == user.id).order_by(X.id)).scalars().all()
    T = models.StudyStep
    steps = db.execute(select(T).where(T.user_id == user.id).order_by(T.id)).scalars().all()
    AT = models.AnchorTrial
    anchor_rows = db.execute(select(AT).where(AT.user_id == user.id).order_by(AT.id)).scalars().all()

    SM = models.SkillMastery
    mastery_rows = db.execute(select(SM).where(SM.user_id == user.id).order_by(SM.id)).scalars().all()

    CU = models.CalibrationUpdate
    calibration = db.execute(select(CU).where(CU.user_id == user.id).order_by(CU.id)).scalars().all()

    consents = db.execute(
        select(models.ConsentRecord).where(models.ConsentRecord.user_id == user.id).order_by(models.ConsentRecord.id)
    ).scalars().all()
    return {
        "user": {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role,
                 "created_at": user.created_at.isoformat() if user.created_at else None},
        "consent_records": [row(c) for c in consents],
        "experiment_assignments": [row(a) for a in assignments],
        "experiment_exposures": [row(x) for x in exposures],
        "study_steps": [row(t) for t in steps],
        "anchor_trials": [row(t) for t in anchor_rows],
        "skill_mastery": [row(m) for m in mastery_rows],
        "calibration_updates": [row(c) for c in calibration],
        "sessions": list(by_session.values()),
    }
