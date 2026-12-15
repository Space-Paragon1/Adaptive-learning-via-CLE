"""The LLM tutor (app/llm_tutor.py).

POST /tutor/ask                         a hint or explanation for the learner's current problem (logged)
POST /tutor/responses/{id}/rating       whether the learner found the reply helpful
GET  /tutor/log                         researchers: every logged turn, newest first, with guardrail counts
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import experiments, llm_tutor, models, predictions
from ..auth import get_owned_session, require_researcher, require_user
from ..db import get_db
from ..problems import get_problem
from ..ratelimit import limiter
from ..settings import settings
from ..timestamps import now_ms

router = APIRouter(prefix="/tutor", tags=["tutor"])


class AskIn(BaseModel):
    session_id: str
    problem_id: str
    kind: Literal["hint", "explain"] = "hint"
    code: str = Field(default="", max_length=20000)
    error: str | None = Field(default=None, max_length=4000)
    question: str | None = Field(default=None, max_length=500)
    more: bool = False  # "more help": one scaffolding level up from the last reply


class AskOut(BaseModel):
    response_id: int
    message: str
    level: int
    level_name: str
    source: Literal["llm", "fallback"]
    concept: str | None


class RatingIn(BaseModel):
    helpful: bool


@router.post("/ask", response_model=AskOut)
@limiter.limit("20/minute")
def ask(request: Request, payload: AskIn, db: Session = Depends(get_db), user: models.User = Depends(require_user)):
    sess = get_owned_session(db, payload.session_id, user)
    problem = get_problem(payload.problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    assigned = experiments.variant_for_session(db, payload.session_id)
    variant = assigned[1] if assigned else experiments.DEFAULT_VARIANT
    if not llm_tutor.enabled_for(variant.tutor):
        raise HTTPException(status_code=403, detail="tutor_off")
    if llm_tutor.requests_in_session(db, payload.session_id) >= settings.LLM_TUTOR_MAX_PER_SESSION:
        raise HTTPException(status_code=429, detail="tutor_session_limit")
    load = None
    if variant.sequencing != "fixed":
        load = predictions.serve(db, payload.session_id, sess.user_id, now_ms(), "tutor",
                                 use_ml=variant.sequencing != "heuristic").label
    row = llm_tutor.tutor(db, payload.session_id, user.id, problem, load, payload.kind, payload.code,
                          payload.error, (payload.question or "").strip() or None, payload.more)
    if assigned:
        experiments.log_exposure(db, assigned[0], "tutor", payload.session_id)
    db.commit()
    return llm_tutor.to_out(row)


@router.post("/responses/{response_id}/rating")
def rate(response_id: int, payload: RatingIn, db: Session = Depends(get_db),
         user: models.User = Depends(require_user)):
    row = db.get(models.TutorResponse, response_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Response not found")
    row.helpful = payload.helpful
    db.commit()
    return {"ok": True}


@router.get("/log")
def log(limit: int = 200, offset: int = 0, problem_id: str | None = None, guardrail: str | None = None,
        db: Session = Depends(get_db), _: models.User = Depends(require_researcher)):
    """The audit log: what the model said, what the learner saw, and why anything was blocked."""
    T = models.TutorResponse
    q = select(T)
    if problem_id:
        q = q.where(T.problem_id == problem_id)
    if guardrail:
        q = q.where(T.guardrail == guardrail)
    rows = db.execute(q.order_by(T.id.desc()).limit(max(1, min(limit, 1000))).offset(max(0, offset))).scalars()
    counts: dict[str, int] = {g: n for g, n in db.execute(
        select(T.guardrail, func.count(T.id)).group_by(T.guardrail)
    ).all()}
    helpful: dict[bool | None, int] = {h: n for h, n in db.execute(
        select(T.helpful, func.count(T.id)).where(T.helpful.is_not(None)).group_by(T.helpful)
    ).all()}
    cols = [c.name for c in T.__table__.columns]
    return {
        "guardrail_counts": counts,
        "helpful": {"yes": helpful.get(True, 0), "no": helpful.get(False, 0)},
        "responses": [{c: getattr(r, c) for c in cols} for r in rows],
    }
