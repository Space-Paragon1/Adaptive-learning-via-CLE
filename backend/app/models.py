from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow():
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    # "student" | "instructor" | "researcher" | "admin" (see app.auth.ROLES)
    role: Mapped[str] = mapped_column(String, nullable=False, default="student", server_default="student")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    consents = relationship(
        "ConsentRecord", back_populates="user", cascade="all, delete-orphan", order_by="ConsentRecord.id"
    )


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    user_id: Mapped[str | None] = mapped_column(String, ForeignKey("users.id"), nullable=True)

    consent_telemetry: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    consent_webcam: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # On-device privacy mode: the camera may run, but its features never reach the server
    # (app/on_device.py). Such a session never has consent_webcam.
    webcam_on_device: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False,
                                                   server_default=false())

    user = relationship("User", back_populates="sessions")
    events = relationship("Event", back_populates="session", cascade="all, delete-orphan")
    webcam = relationship("WebcamFeature", back_populates="session", cascade="all, delete-orphan")
    labels = relationship("EffortLabel", back_populates="session", cascade="all, delete-orphan")
    probes = relationship("EffortProbe", cascade="all, delete-orphan")
    submissions = relationship("Submission", back_populates="session", cascade="all, delete-orphan")
    experiment_assignment = relationship(
        "ExperimentAssignment", back_populates="session", uselist=False, cascade="all, delete-orphan"
    )


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Raw client clock and server receive time (see app/timestamps.py); ts_ms is server time.
    client_ts_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Event schema version the client sent (app/event_schema.py).
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    session = relationship("Session", back_populates="events")

Index("ix_events_session_ts", Event.session_id, Event.ts_ms)


class WebcamFeature(Base):
    __tablename__ = "webcam_features"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Raw client clock and server receive time (see app/timestamps.py); ts_ms is server time.
    client_ts_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    face_present: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    gaze_on_screen: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    gaze_dispersion: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    blink_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    head_motion: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    away_events: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Tracking quality: frames processed, frame rate, and whether the blink
    # baseline was calibrated (blink_rate is 0 before). Null for older rows.
    frames: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    calibrated: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    session = relationship("Session", back_populates="webcam")

Index("ix_webcam_session_ts", WebcamFeature.session_id, WebcamFeature.ts_ms)


class EffortLabel(Base):
    __tablename__ = "effort_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Raw client clock and server receive time (see app/timestamps.py); ts_ms is server time.
    client_ts_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    rating_1_7: Mapped[int] = mapped_column(Integer, nullable=False)

    session = relationship("Session", back_populates="labels")

Index("ix_labels_session_ts", EffortLabel.session_id, EffortLabel.ts_ms)


class EffortProbe(Base):
    """One experience-sampling prompt: a Paas (1992) 1-9 mental-effort rating, or a skip.

    ``ts_ms`` is when the prompt appeared (server time), and the rating describes
    the ``window_ms`` before it: the label's feature window ends there, not at
    the moment the learner answered.
    """
    __tablename__ = "effort_probes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    client_ts_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # None when skipped or timed out.
    rating_1_9: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "timer" (every few minutes), "after_problem" or "manual"
    trigger: Mapped[str] = mapped_column(String, nullable=False)
    window_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    problem_id: Mapped[str | None] = mapped_column(String, nullable=True)
    response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

Index("ix_probes_session_ts", EffortProbe.session_id, EffortProbe.ts_ms)


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    problem_id: Mapped[str] = mapped_column(String, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    tests_passed: Mapped[int] = mapped_column(Integer, default=0)
    tests_total: Mapped[int] = mapped_column(Integer, default=0)
    hidden_passed: Mapped[int] = mapped_column(Integer, default=0)
    hidden_total: Mapped[int] = mapped_column(Integer, default=0)
    # Item version (content YAML) the code was graded against, so analyses can
    # tell results apart after an item's tests change.
    problem_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # How the item was presented when this was submitted (app/item_types.py).
    item_type: Mapped[str] = mapped_column(String, nullable=False, default="full", server_default="full")
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    session = relationship("Session", back_populates="submissions")

Index("ix_submissions_session", Submission.session_id)


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    assignments = relationship("ExperimentAssignment", back_populates="experiment")


class ExperimentAssignment(Base):
    """A user's variant in one experiment (see app/experiments.py).

    Rows from before per-user assignment have a session_id and no user_id.
    """
    __tablename__ = "experiment_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str | None] = mapped_column(String, ForeignKey("sessions.id"), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String, ForeignKey("users.id"), nullable=True)
    experiment_id: Mapped[str] = mapped_column(String, ForeignKey("experiments.id"), nullable=False)
    variant: Mapped[str] = mapped_column(String, nullable=False)
    stratum: Mapped[str | None] = mapped_column(String, nullable=True)
    assigned_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    session = relationship("Session", back_populates="experiment_assignment")
    experiment = relationship("Experiment", back_populates="assignments")

Index("ix_assignment_session", ExperimentAssignment.session_id)
Index("ux_assignment_experiment_user", ExperimentAssignment.experiment_id, ExperimentAssignment.user_id, unique=True)


class ExperimentExposure(Base):
    """One moment a variant changed what the learner got."""
    __tablename__ = "experiment_exposures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(String, ForeignKey("experiments.id"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String, ForeignKey("users.id"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String, ForeignKey("sessions.id"), nullable=True)
    variant: Mapped[str] = mapped_column(String, nullable=False)
    # "session" (UI settings applied) or "sequencing" (a next-problem decision)
    surface: Mapped[str] = mapped_column(String, nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

Index("ix_exposure_experiment", ExperimentExposure.experiment_id, ExperimentExposure.variant)
Index("ix_exposure_user", ExperimentExposure.user_id)


class ConsentRecord(Base):
    """One consent decision. Append-only: the latest row for a user is current."""

    __tablename__ = "consent_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False)
    consent_version: Mapped[str] = mapped_column(String, nullable=False)
    age_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    participate: Mapped[bool] = mapped_column(Boolean, nullable=False)
    telemetry: Mapped[bool] = mapped_column(Boolean, nullable=False)
    webcam: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Open data release (app/open_data.py): opt-in, off unless chosen.
    share_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    user = relationship("User", back_populates="consents")

Index("ix_consent_user", ConsentRecord.user_id, ConsentRecord.id)


class StudyStep(Base):
    """One completed step of an experiment's study flow (see app/study.py).

    Steps: pretest, learning, posttest, sus, retention. Each is done once per
    user per experiment; tests store the form taken and the answers given.
    """
    __tablename__ = "study_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False)
    experiment_id: Mapped[str] = mapped_column(String, ForeignKey("experiments.id"), nullable=False)
    step: Mapped[str] = mapped_column(String, nullable=False)
    form: Mapped[str | None] = mapped_column(String, nullable=True)
    answers: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

Index("ux_study_step", StudyStep.experiment_id, StudyStep.user_id, StudyStep.step, unique=True)
Index("ix_study_step_user", StudyStep.user_id)



class AnchorTrial(Base):
    """One trial of the objective anchor: a known-easy or known-hard problem (app/anchor.py)."""
    __tablename__ = "anchor_trials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(String, ForeignKey("experiments.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    problem_id: Mapped[str] = mapped_column(String, nullable=False)
    condition: Mapped[str] = mapped_column(String, nullable=False)  # "easy" | "hard"
    started_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ended_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String, nullable=True)  # "solved" | "timeout"

Index("ux_anchor_position", AnchorTrial.experiment_id, AnchorTrial.user_id, AnchorTrial.position, unique=True)
Index("ix_anchor_session", AnchorTrial.session_id)


class LoadPrediction(Base):
    """A load estimate served to a learner, with the model that made it (app/model_registry.py).

    ``shadow_*``: what the shadow model, if one was set, said at the same moment.
    It is logged, never shown, so a new model can be compared before promotion.
    """
    __tablename__ = "load_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)  # end of the feature window
    context: Mapped[str] = mapped_column(String, nullable=False)  # "load" | "sequencing" | "policy" | "tutor"
    model_version: Mapped[str] = mapped_column(String, nullable=False)  # "heuristic" if no model
    load_score: Mapped[float] = mapped_column(Float, nullable=False)
    label: Mapped[str] = mapped_column(String, nullable=False)
    shadow_version: Mapped[str | None] = mapped_column(String, nullable=True)
    shadow_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    shadow_label: Mapped[str | None] = mapped_column(String, nullable=True)

Index("ix_load_predictions_session_ts", LoadPrediction.session_id, LoadPrediction.ts_ms)


class ItemPresentation(Base):
    """An item shown to a learner as a given type (worked, faded, Parsons...; app/item_types.py).

    Logged by the server when it builds the view, so analyses (and the learner
    model) know which supports, including the full solution, a learner had seen.
    """
    __tablename__ = "item_presentations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    problem_id: Mapped[str] = mapped_column(String, nullable=False)
    problem_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_type: Mapped[str] = mapped_column(String, nullable=False)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String, nullable=False, default="learner")  # "learner" | "policy"
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

Index("ix_item_presentations_session", ItemPresentation.session_id, ItemPresentation.ts_ms)


class SkillMastery(Base):
    """A learner's Elo ability on one skill (app/learner_model.py)."""
    __tablename__ = "skill_mastery"
    __table_args__ = (UniqueConstraint("user_id", "skill", name="uq_skill_mastery_user_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False)
    skill: Mapped[str] = mapped_column(String, nullable=False)
    theta: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class PolicyDecision(Base):
    """One instructional move chosen by the policy (app/policy.py), with its propensity.

    ``reward`` (0/1) is set from the learner's next graded submission in the session,
    so logged decisions support off-policy evaluation.
    """
    __tablename__ = "policy_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String, ForeignKey("users.id"), nullable=True)
    problem_id: Mapped[str] = mapped_column(String, nullable=False)
    skill: Mapped[str] = mapped_column(String, nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trigger: Mapped[str] = mapped_column(String, nullable=False)
    load_label: Mapped[str | None] = mapped_column(String, nullable=True)
    mastery: Mapped[float] = mapped_column(Float, nullable=False)
    context: Mapped[str] = mapped_column(String, nullable=False)  # "<load>:<mastery band>"
    policy: Mapped[str] = mapped_column(String, nullable=False)  # "rules" | "bandit" | "off"
    candidates: Mapped[list] = mapped_column(JSON, nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)
    propensity: Mapped[float] = mapped_column(Float, nullable=False)
    # Whether the learner took the suggested move (None: not shown, or no answer yet).
    accepted: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    reward: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rewarded_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

Index("ix_policy_decisions_session", PolicyDecision.session_id, PolicyDecision.reward)
Index("ix_policy_decisions_context", PolicyDecision.context, PolicyDecision.action)
Index("ix_load_predictions_shadow", LoadPrediction.shadow_version)


class TrainingJob(Base):
    """A background retraining run (POST /admin/retrain)."""
    __tablename__ = "training_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    status: Mapped[str] = mapped_column(String, nullable=False)  # queued | running | succeeded | failed
    requested_by: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    finished_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    n_samples: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)


class LtiPlatform(Base):
    """An LMS registered as an LTI 1.3 platform (app/lti.py). One row per (issuer, client_id)."""
    __tablename__ = "lti_platforms"
    __table_args__ = (UniqueConstraint("issuer", "client_id", name="uq_lti_platform"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    issuer: Mapped[str] = mapped_column(String, nullable=False)
    client_id: Mapped[str] = mapped_column(String, nullable=False)
    # Deployments of the tool on this platform that may launch it.
    deployment_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    auth_login_url: Mapped[str] = mapped_column(String, nullable=False)  # the platform's OIDC auth endpoint
    jwks_url: Mapped[str] = mapped_column(String, nullable=False)  # the platform's public keys
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class LtiIdentity(Base):
    """Links a platform user (issuer + sub) to a local account. Platform emails are never trusted for this."""
    __tablename__ = "lti_identities"
    __table_args__ = (UniqueConstraint("platform_id", "sub", name="uq_lti_identity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform_id: Mapped[int] = mapped_column(Integer, ForeignKey("lti_platforms.id"), nullable=False)
    sub: Mapped[str] = mapped_column(String, nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class LtiLaunch(Base):
    """One OIDC login: its state and nonce, each usable once, until ``expires_ms``."""
    __tablename__ = "lti_launches"

    state: Mapped[str] = mapped_column(String, primary_key=True)
    nonce: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    platform_id: Mapped[int] = mapped_column(Integer, ForeignKey("lti_platforms.id"), nullable=False)
    expires_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())


class CalibrationUpdate(Base):
    """One learner's opt-in contribution to the federated calibration (app/on_device.py).

    Two clipped, noised numbers: how far their on-device calibration moved from the
    global one. The latest per learner and model version counts.
    """
    __tablename__ = "calibration_updates"
    __table_args__ = (UniqueConstraint("user_id", "model_version", name="uq_calibration_user_model"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False)
    model_version: Mapped[str] = mapped_column(String, nullable=False)
    d_slope: Mapped[float] = mapped_column(Float, nullable=False)
    d_intercept: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)


class TutorResponse(Base):
    """One LLM tutor turn (app/llm_tutor.py): the request, the model's reply, and what was shown.

    ``guardrail`` is "ok" or why the reply was replaced by the authored hint
    (``source`` "fallback"); ``raw_reply`` keeps the model's text either way.
    """
    __tablename__ = "tutor_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String, ForeignKey("users.id"), nullable=True)
    problem_id: Mapped[str] = mapped_column(String, nullable=False)
    ts_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)  # "hint" | "explain"
    level: Mapped[int] = mapped_column(Integer, nullable=False)  # scaffolding level 1-3
    load_label: Mapped[str | None] = mapped_column(String, nullable=True)
    mastery: Mapped[float] = mapped_column(Float, nullable=False)
    mastery_band: Mapped[str] = mapped_column(String, nullable=False)
    question: Mapped[str | None] = mapped_column(Text, nullable=True)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    error_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String, nullable=True)
    stop_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    concept: Mapped[str | None] = mapped_column(String, nullable=True)
    guardrail: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)  # "llm" | "fallback"
    shown: Mapped[str] = mapped_column(Text, nullable=False)
    helpful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # the learner's rating


Index("ix_tutor_session_problem", TutorResponse.session_id, TutorResponse.problem_id)
