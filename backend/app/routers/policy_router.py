"""Learner model and instructional policy (app/learner_model.py, app/policy.py).

POST /policy/decide        the next instructional move for the learner's current problem (logged)
POST /policy/decisions/{id}/response   whether the learner took the suggested move
GET  /me/mastery           the learner's mastery per skill
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import experiments, learner_model, models, policy, predictions
from ..auth import get_owned_session, require_user
from ..db import get_db
from ..problems import SKILLS, get_problem
from ..timestamps import now_ms

router = APIRouter(tags=["policy"])


class DecideIn(BaseModel):
    session_id: str
    problem_id: str
    # What prompted the decision: a wrong submission, a HIGH load reading, the learner asking.
    trigger: Literal["wrong_answer", "high_load", "low_load", "manual", "next_problem"] = "manual"


class DecisionOut(BaseModel):
    decision_id: int
    action: str
    item_type: str | None  # the item type to present, for worked_example / parsons / subgoals
    policy: str
    propensity: float
    load_label: str | None
    mastery: float
    mastery_band: str
    candidates: list[str]


class ResponseIn(BaseModel):
    accepted: bool


class MasteryOut(BaseModel):
    skill: str
    title: str
    mastery: float
    band: str
    attempts: int


@router.post("/policy/decide", response_model=DecisionOut)
def decide(payload: DecideIn, db: Session = Depends(get_db), user: models.User = Depends(require_user)):
    sess = get_owned_session(db, payload.session_id, user)
    problem = get_problem(payload.problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    assigned = experiments.variant_for_session(db, payload.session_id)
    variant = assigned[1] if assigned else experiments.DEFAULT_VARIANT
    load = None
    if variant.sequencing != "fixed":
        load = predictions.serve(db, payload.session_id, sess.user_id, now_ms(), "policy",
                                 use_ml=variant.sequencing != "heuristic").label
    d = policy.decide(db, payload.session_id, user.id, problem, load, variant.policy, payload.trigger)
    if assigned:
        experiments.log_exposure(db, assigned[0], "policy", payload.session_id)
    db.commit()
    return DecisionOut(decision_id=d.id, action=d.action, item_type=d.item_type, policy=d.policy,
                       propensity=d.propensity, load_label=d.load, mastery=d.mastery,
                       mastery_band=d.mastery_band, candidates=d.candidates)


@router.post("/policy/decisions/{decision_id}/response")
def respond(decision_id: int, payload: ResponseIn, db: Session = Depends(get_db),
            user: models.User = Depends(require_user)):
    d = db.get(models.PolicyDecision, decision_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status_code=404, detail="Decision not found")
    d.accepted = payload.accepted
    db.commit()
    return {"ok": True}


@router.get("/me/mastery", response_model=list[MasteryOut])
def my_mastery(db: Session = Depends(get_db), user: models.User = Depends(require_user)):
    return [MasteryOut(skill=s.skill, title=SKILLS[s.skill].title, mastery=s.mastery,
                       band=learner_model.band(s.mastery), attempts=s.attempts)
            for s in learner_model.states(db, user.id).values()]
