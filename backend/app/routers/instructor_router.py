"""Instructor view: class-level aggregates only (instructor role and above).

GET /instructor/hotspots  items that overload many learners, worst first
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import instructor
from ..auth import require_instructor
from ..db import get_db

router = APIRouter(prefix="/instructor", tags=["instructor"], dependencies=[Depends(require_instructor)])


@router.get("/hotspots")
def hotspots(days: int | None = Query(90, ge=1, le=3650), db: Session = Depends(get_db)):
    # min_learners is fixed: lowering it would let an instructor single out a learner.
    return instructor.hotspots(db, days=days)
