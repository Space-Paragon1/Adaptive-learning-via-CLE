import logging
import time as _time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from .. import anchor, crud, experiments, item_types, learner_model, models, policy, predictions, schemas, study
from ..auth import get_owned_session, require_user
from ..db import get_db
from ..observability import observe_grading
from ..problems import get_all_problems, get_problem
from ..ratelimit import limiter
from ..sequencer import MAX_DIFFICULTY, MIN_DIFFICULTY, evaluate_submission, select_next_problem
from ..settings import settings
from ..timestamps import now_ms

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/problems", tags=["problems"])


Language = Literal["javascript", "python"]


@router.get("", response_model=list[schemas.ProblemListItem])
def list_problems(language: Language | None = None):
    return [
        {"id": p["id"], "title": p["title"], "difficulty": p["difficulty"], "category": p["category"],
         "language": p.get("language", "javascript")}
        for p in get_all_problems()
        if language is None or p.get("language", "javascript") == language
    ]


@router.get("/{problem_id}", response_model=schemas.ProblemOut)
def get_problem_detail(problem_id: str):
    p = get_problem(problem_id)
    if not p:
        raise HTTPException(status_code=404, detail="Problem not found")
    return p


@router.get("/{problem_id}/as/{item_type}", response_model=schemas.ItemViewOut)
def get_item_view(
    problem_id: str,
    item_type: str,
    session_id: str,
    level: int = Query(1, ge=1, le=20),
    source: Literal["learner", "policy"] = "learner",
    db: Session = Depends(get_db),
    user: models.User = Depends(require_user),
):
    """``problem_id`` presented as a worked example, subgoal walkthrough, faded or
    completion problem, Parsons problem or plain problem; the view is logged."""
    p = get_problem(problem_id)
    if not p:
        raise HTTPException(status_code=404, detail="Problem not found")
    if item_type not in item_types.ITEM_TYPES:
        raise HTTPException(status_code=404, detail="Unknown item type")
    get_owned_session(db, session_id, user)
    view = item_types.view(p, item_type, level, seed=session_id)
    db.add(models.ItemPresentation(session_id=session_id, problem_id=problem_id, problem_version=p.get("version"),
                                   item_type=item_type, level=view["level"], source=source, ts_ms=now_ms()))
    db.commit()
    return view


def _current_load_label(db: Session, session_id: str, sequencing: str = "ml") -> str | None:
    """The load label that drives sequencing, as the learner's variant says.

    ``ml``: the shared path (model, else heuristic). ``heuristic``: the rule-based
    estimate only. ``fixed``: no adaptation to load.
    """
    if sequencing == "fixed":
        return None
    try:
        sess = db.get(models.Session, session_id)
        est = predictions.serve(db, session_id, sess.user_id if sess else None, now_ms(), "sequencing",
                                use_ml=sequencing != "heuristic")
        return est.label
    except Exception:
        logger.exception("Load estimate for sequencing failed")
        return None


def _anchor_problem(db: Session, session_id: str) -> dict | None:
    """The objective-anchor trial to serve, during a study's learning phase (app/anchor.py)."""
    found = study.study_experiment(db)
    if not found or not found[2].anchor_pairs:
        return None
    exp, _, cfg = found
    s = db.get(models.Session, session_id)
    if s is None or s.user_id is None:
        return None
    if study.stage_of(cfg, study.steps_done(db, exp.id, s.user_id), now_ms()) != "learning":
        return None
    solved = set(crud.get_user_solved_problem_ids(db, s.user_id))
    picked = anchor.next_anchor_problem(db, exp, cfg.anchor_pairs, s.user_id, session_id, solved)
    db.commit()
    if picked is None:
        return None
    problem, trial = picked
    return {**problem, "move_on_at_ms": trial.started_at_ms + anchor.TRIAL_CAP_MS, "server_now_ms": now_ms()}


def _choose_next(db: Session, session_id: str, current_difficulty: int | None, harder: bool = False,
                 language: str = "javascript") -> dict | None:
    # Anchor trials are JavaScript items (the study's design), whatever the learner picked.
    anchored = _anchor_problem(db, session_id) if language == "javascript" else None
    if anchored is not None:
        return anchored
    solved = crud.get_solved_problem_ids(db, session_id)
    if current_difficulty is None:
        current_difficulty = crud.get_last_solved_difficulty(db, session_id)
    if harder:  # the policy's "harder" move: one level up, whatever the load estimate says
        level = min(MAX_DIFFICULTY, (current_difficulty or MIN_DIFFICULTY) + 1)
        return select_next_problem(solved, None, level, language=language)
    assigned = experiments.variant_for_session(db, session_id)
    sequencing = assigned[1].sequencing if assigned else experiments.DEFAULT_VARIANT.sequencing
    choice = select_next_problem(solved, _current_load_label(db, session_id, sequencing), current_difficulty,
                                 language=language)
    if assigned:
        experiments.log_exposure(db, assigned[0], "sequencing", session_id)
    db.commit()  # the exposure and the logged load estimate
    return choice


@router.get("/next/{session_id}", response_model=schemas.ProblemOut)
def get_next_problem(
    session_id: str,
    harder: bool = False,
    language: Language = "javascript",
    db: Session = Depends(get_db),
    user: models.User = Depends(require_user),
):
    get_owned_session(db, session_id, user)
    problem = _choose_next(db, session_id, None, harder=harder, language=language)
    if not problem:
        raise HTTPException(status_code=404, detail="All problems solved")
    return problem


@router.post("/submit", response_model=schemas.SubmissionOut)
@limiter.limit("30/minute")
def submit_solution(
    request: Request,
    payload: schemas.SubmissionIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_user),
):
    problem = get_problem(payload.problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    get_owned_session(db, payload.session_id, user)
    started = _time.perf_counter()
    result = evaluate_submission(payload.problem_id, payload.code)
    observe_grading(
        settings.GRADER_BACKEND.lower(),
        "correct" if result["correct"] else (result.get("error_kind") or "wrong"),
        _time.perf_counter() - started,
    )

    crud.add_submission(
        db,
        session_id=payload.session_id,
        problem_id=payload.problem_id,
        code=payload.code,
        correct=result["correct"],
        tests_passed=result["tests_passed"],
        tests_total=result["tests_total"],
        hidden_passed=result.get("hidden_passed", 0),
        hidden_total=result.get("hidden_total", 0),
        problem_version=problem.get("version"),
        item_type=payload.item_type,
    )
    mastery: dict[str, float] = {}
    if result.get("error_kind") != "infra":  # a grader failure says nothing about the learner
        support = learner_model.support_seen(db, payload.session_id, problem["id"], payload.item_type)
        mastery = learner_model.update(db, user.id, problem, result["correct"], support)
        policy.reward_open(db, payload.session_id, result["correct"])
    db.commit()

    next_problem_id = None
    if result["correct"]:
        nxt = _choose_next(db, payload.session_id, problem["difficulty"],
                           language=problem.get("language", "javascript"))
        if nxt:
            next_problem_id = nxt["id"]

    return {
        "correct": result["correct"],
        "tests_passed": result["tests_passed"],
        "tests_total": result["tests_total"],
        "hidden_passed": result.get("hidden_passed", 0),
        "hidden_total": result.get("hidden_total", 0),
        "mastery": mastery,
        "errors": result.get("errors", []),
        "error_kind": result.get("error_kind"),
        "next_problem_id": next_problem_id,
    }
