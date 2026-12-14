"""Study flow endpoints (see app/study.py).

GET  /study/state              which step the learner is on
GET  /study/assessment         the current test's items (no answers)
POST /study/assessment         submit the current test
POST /study/learning/finish    end the learning phase (after the minimum time)
GET  /study/tlx                the NASA-TLX subscales
POST /study/tlx                submit the NASA-TLX
GET  /study/sus                the SUS items
POST /study/sus                submit the SUS
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import crud, models, study
from ..auth import require_user
from ..db import get_db
from ..study_instruments import (
    ASSESSMENT_FORMS,
    ASSESSMENT_MAX,
    SUS_ITEMS,
    TLX_ITEMS,
    public_items,
    score_assessment,
    sus_score,
    tlx_score,
)
from ..timestamps import now_ms

router = APIRouter(prefix="/study", tags=["study"])


class AssessmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: Literal["pretest", "posttest", "retention"]
    answers: dict[str, Annotated[int, Field(ge=0, le=3)]]


class SusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: Annotated[list[Annotated[int, Field(ge=1, le=5)]], Field(min_length=10, max_length=10)]


class TlxIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, Annotated[int, Field(ge=0, le=100, multiple_of=5)]]


def _context(db: Session, user: models.User):
    """The study, the user's steps so far and their stage; 409 when no study runs."""
    if crud.current_consent(db, user.id) is None:
        raise HTTPException(status_code=403, detail="consent_required")
    found = study.study_experiment(db)
    if not found:
        raise HTTPException(status_code=409, detail="No study is running")
    exp, _, cfg = found
    done = study.steps_done(db, exp.id, user.id)
    return exp, cfg, study.stage_of(cfg, done, now_ms())


def _expect_stage(stage: str, wanted: str) -> None:
    if stage != wanted:
        raise HTTPException(status_code=409, detail=f"The study is at the {stage} step")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        # The same step submitted twice at once: the first one counts.
        db.rollback()
        raise HTTPException(status_code=409, detail="This step is already done") from None


@router.get("/state")
def get_state(user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    return study.state(db, user)


@router.get("/assessment")
def get_assessment(user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    exp, _, stage = _context(db, user)
    if stage not in study.TESTS:
        raise HTTPException(status_code=409, detail=f"The study is at the {stage} step")
    form = study.forms_for(user.id, exp.id)[stage]
    return {"step": stage, "items": public_items(form)}


@router.post("/assessment")
def submit_assessment(
    payload: AssessmentIn, user: models.User = Depends(require_user), db: Session = Depends(get_db),
):
    exp, _, stage = _context(db, user)
    _expect_stage(stage, payload.step)
    form = study.forms_for(user.id, exp.id)[stage]
    ids = {item["id"] for item in ASSESSMENT_FORMS[form]}
    if set(payload.answers) != ids:
        raise HTTPException(status_code=422, detail="Answer every question, and only this test's questions")
    study.record(
        db, exp.id, user.id, stage, form=form, answers=payload.answers,
        score=score_assessment(form, payload.answers), max_score=ASSESSMENT_MAX,
    )
    _commit(db)
    return study.state(db, user)


@router.post("/learning/finish")
def finish_learning(user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    exp, cfg, stage = _context(db, user)
    _expect_stage(stage, "learning")
    pre = study.steps_done(db, exp.id, user.id)["pretest"]
    if now_ms() < pre.ts_ms + cfg.learning_minutes * 60_000:
        raise HTTPException(status_code=409, detail="The learning phase isn't over yet")
    study.record(db, exp.id, user.id, "learning")
    _commit(db)
    return study.state(db, user)


@router.get("/tlx")
def get_tlx(user: models.User = Depends(require_user)):
    return {"items": TLX_ITEMS, "scale": {"min": 0, "max": 100, "step": 5}}


@router.post("/tlx")
def submit_tlx(payload: TlxIn, user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    exp, _, stage = _context(db, user)
    _expect_stage(stage, "tlx")
    try:
        score = tlx_score(payload.answers)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    study.record(db, exp.id, user.id, "tlx", answers=payload.answers, score=score, max_score=100)
    _commit(db)
    return study.state(db, user)


@router.get("/sus")
def get_sus(user: models.User = Depends(require_user)):
    return {"items": SUS_ITEMS, "scale": {"min": 1, "max": 5, "min_label": "Strongly disagree",
                                          "max_label": "Strongly agree"}}


@router.post("/sus")
def submit_sus(payload: SusIn, user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    exp, _, stage = _context(db, user)
    _expect_stage(stage, "sus")
    study.record(db, exp.id, user.id, "sus", answers=payload.answers, score=sus_score(payload.answers), max_score=100)
    _commit(db)
    return study.state(db, user)
