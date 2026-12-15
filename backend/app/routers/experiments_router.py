import csv
import io
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import crud, experiments, models, research, schemas, study
from ..auth import require_researcher
from ..db import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/experiments", tags=["experiments"], dependencies=[Depends(require_researcher)])


@router.post("", response_model=schemas.ExperimentOut)
def create_experiment(payload: schemas.ExperimentCreate, db: Session = Depends(get_db)):
    """Create an experiment. Its config must name 2-6 variants (see app/experiments.py)."""
    try:
        config = experiments.ExperimentConfig.model_validate(payload.config)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"Invalid experiment config: {e.errors()[0]['msg']}") from None
    exp = crud.create_experiment(db, payload.name, config.model_dump())
    db.commit()
    db.refresh(exp)
    return {"id": exp.id, "name": exp.name, "config": exp.config, "active": exp.active}


@router.get("")
def list_experiments(db: Session = Depends(get_db)):
    """All experiments, newest first, with their participant counts (2 queries)."""
    A = models.ExperimentAssignment
    counts: dict[str, int] = {e: n for e, n in db.execute(
        select(A.experiment_id, func.count(A.id)).where(A.user_id.is_not(None)).group_by(A.experiment_id)
    ).all()}
    rows = db.execute(select(models.Experiment).order_by(models.Experiment.created_at.desc())).scalars().all()
    return [
        {"id": e.id, "name": e.name, "active": e.active, "config": e.config,
         "created_at": e.created_at.isoformat() if e.created_at else None,
         "participants": counts.get(e.id, 0), "study": bool((e.config or {}).get("study"))}
        for e in rows
    ]


@router.get("/{experiment_id}", response_model=schemas.ExperimentOut)
def get_experiment(experiment_id: str, db: Session = Depends(get_db)):
    from ..models import Experiment
    exp = db.get(Experiment, experiment_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return {"id": exp.id, "name": exp.name, "config": exp.config, "active": exp.active}


@router.patch("/{experiment_id}", response_model=schemas.ExperimentOut)
def set_experiment_active(experiment_id: str, payload: schemas.ExperimentUpdate, db: Session = Depends(get_db)):
    """Start or stop an experiment. Existing assignments are kept either way."""
    from ..models import Experiment
    exp = db.get(Experiment, experiment_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")
    exp.active = payload.active
    db.commit()
    return {"id": exp.id, "name": exp.name, "config": exp.config, "active": exp.active}


@router.get("/{experiment_id}/participants.csv")
def participants_csv(experiment_id: str, db: Session = Depends(get_db)):
    """One de-identified row per participant: the input of analysis/primary.py and analysis/pilot.py."""
    if not db.get(models.Experiment, experiment_id):
        raise HTTPException(status_code=404, detail="Experiment not found")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=study.PARTICIPANT_COLUMNS)
    w.writeheader()
    w.writerows(study.participant_rows(db, experiment_id))
    disposition = f'attachment; filename="participants-{experiment_id}.csv"'
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": disposition})


@router.get("/{experiment_id}/results", response_model=schemas.ExperimentResultsOut)
def get_experiment_results(experiment_id: str, db: Session = Depends(get_db)):
    from ..models import Experiment

    exp = db.get(Experiment, experiment_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")

    variants = crud.variant_submission_stats(db, experiment_id)
    # Every configured arm is listed, including ones nobody is in yet.
    cfg = experiments.parse_config(exp.config or {})
    for v in (cfg.variants if cfg else {}):
        variants.setdefault(v, {"participants": 0, "sessions": 0, "exposures": 0, "total_submissions": 0,
                                "correct_submissions": 0, "completion_rate": 0.0})
    # Learning outcomes when the experiment ran the study flow.
    for v, outcome in study.outcomes(db, experiment_id).items():
        if v in variants:
            variants[v]["study"] = outcome

    # Chi-squared significance test across variants
    p_value = None
    significant = False
    variant_list = list(variants.values())
    if len(variant_list) >= 2:
        try:
            import numpy as np
            from scipy.stats import chi2_contingency
            table = [
                [v["correct_submissions"], v["total_submissions"] - v["correct_submissions"]]
                for v in variant_list
                if v["total_submissions"] > 0
            ]
            if len(table) >= 2 and any(cell > 0 for row in table for cell in row):
                _, p, _, _ = chi2_contingency(np.array(table))
                p_value = round(float(p), 4)
                significant = p_value < 0.05
        except Exception:
            logger.exception("Chi-squared test failed for experiment %s", experiment_id)

    return {
        "experiment_id": experiment_id,
        "variants": variants,
        "p_value": p_value,
        "significant": significant,
        "balance": research.balance(db, exp),
    }
