import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import schemas, crud
from ..db import get_db
from ..features import aggregate_window
from ..ml_inference import predict_load
from ..problems import get_problem, get_all_problems
from ..sequencer import select_next_problem, evaluate_submission

router = APIRouter(prefix="/problems", tags=["problems"])


@router.get("", response_model=list[schemas.ProblemListItem])
def list_problems():
    return [
        {"id": p["id"], "title": p["title"], "difficulty": p["difficulty"], "category": p["category"]}
        for p in get_all_problems()
    ]


@router.get("/{problem_id}", response_model=schemas.ProblemOut)
def get_problem_detail(problem_id: str):
    p = get_problem(problem_id)
    if not p:
        raise HTTPException(status_code=404, detail="Problem not found")
    return p


def _current_load_label(db: Session, session_id: str) -> str | None:
    """Estimate current load through the single shared path (ML model, else heuristic)."""
    try:
        feat = aggregate_window(db, session_id, int(time.time() * 1000))
        _, _, label, _ = predict_load(feat)
        return label
    except Exception:
        return None


def _choose_next(db: Session, session_id: str, current_difficulty: int | None) -> dict | None:
    solved = crud.get_solved_problem_ids(db, session_id)
    if current_difficulty is None:
        current_difficulty = crud.get_last_solved_difficulty(db, session_id)
    return select_next_problem(solved, _current_load_label(db, session_id), current_difficulty)


@router.get("/next/{session_id}", response_model=schemas.ProblemOut)
def get_next_problem(session_id: str, db: Session = Depends(get_db)):
    problem = _choose_next(db, session_id, None)
    if not problem:
        raise HTTPException(status_code=404, detail="All problems solved")
    return problem


@router.post("/submit", response_model=schemas.SubmissionOut)
def submit_solution(payload: schemas.SubmissionIn, db: Session = Depends(get_db)):
    problem = get_problem(payload.problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    result = evaluate_submission(payload.problem_id, payload.code)

    crud.add_submission(
        db,
        session_id=payload.session_id,
        problem_id=payload.problem_id,
        code=payload.code,
        correct=result["correct"],
        tests_passed=result["tests_passed"],
        tests_total=result["tests_total"],
    )
    db.commit()

    next_problem_id = None
    if result["correct"]:
        nxt = _choose_next(db, payload.session_id, problem["difficulty"])
        if nxt:
            next_problem_id = nxt["id"]

    return {
        "correct": result["correct"],
        "tests_passed": result["tests_passed"],
        "tests_total": result["tests_total"],
        "errors": result.get("errors", []),
        "next_problem_id": next_problem_id,
    }
