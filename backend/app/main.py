from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.orm import Session as DBSession

from . import crud, event_schema, experiments, llm_tutor, models, observability, predictions, schemas, study
from .auth import get_owned_session, require_user
from .db import Base, engine, get_db
from .observability import EVENTS_REJECTED
from .ratelimit import limiter
from .routers.admin_router import router as admin_router
from .routers.analytics_router import router as analytics_router
from .routers.auth_router import router as auth_router
from .routers.experiments_router import router as experiments_router
from .routers.instructor_router import router as instructor_router
from .routers.lti_router import router as lti_router
from .routers.on_device_router import router as on_device_router
from .routers.policy_router import router as policy_router
from .routers.privacy_router import router as privacy_router
from .routers.problems_router import router as problems_router
from .routers.study_router import router as study_router
from .routers.tutor_router import router as tutor_router
from .settings import settings
from .timestamps import ClockCorrection, now_ms


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_for_startup()
    observability.configure_logging()
    observability.configure_sentry()
    # The schema is managed by Alembic (`alembic upgrade head`). create_all is
    # only an opt-in shortcut for throwaway local databases.
    if settings.AUTO_CREATE_TABLES:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]  # slowapi's handler is narrower than Starlette's signature
observability.install(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_origin_regex=settings.ALLOWED_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Lets the frontend attach the request ID to its error reports.
    expose_headers=["X-Request-ID"],
)

app.include_router(auth_router)
app.include_router(problems_router)
app.include_router(experiments_router)
app.include_router(analytics_router)
app.include_router(admin_router)
app.include_router(privacy_router)
app.include_router(study_router)
app.include_router(policy_router)
app.include_router(instructor_router)
app.include_router(lti_router)
app.include_router(on_device_router)
app.include_router(tutor_router)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/sessions", response_model=schemas.SessionOut)
def create_session(
    payload: schemas.SessionCreate,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(require_user),
):
    consent = crud.current_consent(db, user.id)
    if consent is None:
        raise HTTPException(status_code=403, detail="consent_required")
    in_study = study.study_experiment(db)
    if in_study:
        # In a study the tutor is only available during the learning phase.
        exp, _, study_cfg = in_study
        stage = study.stage_of(study_cfg, study.steps_done(db, exp.id, user.id), now_ms())
        if stage != "learning":
            raise HTTPException(status_code=409, detail=f"study_stage:{stage}")
    existing = db.get(models.Session, payload.session_id)
    if existing is not None and existing.user_id != user.id:
        # Never let one user attach to (or re-consent) another user's session.
        raise HTTPException(status_code=409, detail="Session id already in use")
    # A session can never claim more than the participant consented to.
    crud.upsert_session(
        db,
        payload.session_id,
        payload.consent_telemetry and consent.telemetry,
        payload.consent_webcam and consent.webcam,
        user_id=user.id,
        webcam_on_device=payload.webcam_on_device,
    )
    assigned = experiments.assignment_for(db, user)
    variant = assigned[1] if assigned else experiments.DEFAULT_VARIANT
    if assigned:
        experiments.log_exposure(db, assigned[0], "session", payload.session_id)
    db.commit()
    return {
        "session_id": payload.session_id,
        "consent_telemetry": payload.consent_telemetry and consent.telemetry,
        "consent_webcam": payload.consent_webcam and consent.webcam and not payload.webcam_on_device,
        "webcam_on_device": payload.webcam_on_device,
        # The learner sees only the UI settings, never the experiment or arm name.
        "show_load": variant.show_load,
        "ai_tutor": llm_tutor.enabled_for(variant.tutor),
    }


@app.post("/events/batch")
@limiter.limit("120/minute")
def ingest_events(
    request: Request,
    payload: schemas.EventsBatchIn,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(require_user),
):
    s = get_owned_session(db, payload.session_id, user)
    if not s.consent_telemetry:
        raise HTTPException(status_code=403, detail="Telemetry consent not given for this session")
    if payload.schema_version not in event_schema.SUPPORTED_VERSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported schema_version {payload.schema_version}; "
                   f"supported: {list(event_schema.SUPPORTED_VERSIONS)}",
        )
    clock = ClockCorrection.for_batch(payload.sent_at_ms)
    kept, rejected = crud.add_events(
        db, payload.session_id, [e.model_dump() for e in payload.events], clock, payload.schema_version,
    )
    db.commit()
    if rejected:
        EVENTS_REJECTED.inc(len(rejected))
    return {
        "ingested": kept,
        "dropped": len(rejected),
        # Capped so a broken client gets useful feedback without a huge response.
        "rejected": rejected[:20],
        "clock_offset_ms": clock.offset_ms,
    }


@app.get("/events/schema")
def get_event_schema():
    """The telemetry event schema (public: it describes what may be collected)."""
    return event_schema.describe()


@app.post("/webcam/batch")
@limiter.limit("60/minute")
def ingest_webcam(
    request: Request,
    payload: schemas.WebcamBatchIn,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(require_user),
):
    s = get_owned_session(db, payload.session_id, user)
    if not s.consent_webcam:
        raise HTTPException(status_code=403, detail="Webcam consent not given for this session")
    clock = ClockCorrection.for_batch(payload.sent_at_ms)
    feats = [f.model_dump() for f in payload.features]
    kept = crud.add_webcam_features(db, payload.session_id, feats, clock)
    db.commit()
    return {"ingested": kept, "dropped": len(payload.features) - kept}


@app.post("/labels/effort")
@limiter.limit("30/minute")
def ingest_effort_label(
    request: Request,
    payload: schemas.EffortLabelIn,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(require_user),
):
    if not (1 <= payload.rating_1_7 <= 7):
        raise HTTPException(status_code=400, detail="rating_1_7 must be 1..7")
    get_owned_session(db, payload.session_id, user)
    clock = ClockCorrection.for_batch(payload.sent_at_ms)
    if not crud.add_effort_label(db, payload.session_id, payload.ts_ms, payload.rating_1_7, clock):
        raise HTTPException(status_code=400, detail="Label timestamp is too old")
    db.commit()
    return {"ok": True}


@app.post("/labels/paas")
@limiter.limit("30/minute")
def ingest_effort_probe(
    request: Request,
    payload: schemas.EffortProbeIn,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(require_user),
):
    """An experience-sampling response: a Paas 1-9 rating (or a skip) and the time it covers."""
    get_owned_session(db, payload.session_id, user)
    clock = ClockCorrection.for_batch(payload.sent_at_ms)
    if not crud.add_effort_probe(db, payload, clock):
        raise HTTPException(status_code=400, detail="Prompt timestamp is too old")
    db.commit()
    return {"ok": True}


@app.get("/load/{session_id}", response_model=schemas.LoadEstimateOut)
def get_load(
    session_id: str,
    end_ts_ms: int | None = None,
    use_ml: bool = True,
    include_features: bool = False,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(require_user),
):
    sess = get_owned_session(db, session_id, user)
    # Stored events are in server time, so the window defaults to server "now".
    est, feat = predictions.serve_with_features(
        db, session_id, sess.user_id, end_ts_ms if end_ts_ms is not None else now_ms(), "load", use_ml=use_ml)
    db.commit()
    return {
        "features": feat if include_features else None,
        "load_score": est.score,
        "label": est.label,
        "confidence": est.confidence,
        "recommended_action": est.action,
        "model_version": est.model_version,
    }

