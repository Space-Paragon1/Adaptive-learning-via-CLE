"""
Admin endpoints (admin role required).

POST /admin/retrain                  start a background training job (app/training_jobs.py)
GET  /admin/retrain/status           the latest job and the production / shadow models
GET  /admin/retrain/jobs/{id}        one job
GET  /admin/models                   registered versions, and the shadow vs production comparison
POST /admin/models/{version}/promote serve this version to learners
PUT  /admin/models/shadow            set or clear the shadow model
GET  /admin/users            list users and roles
PUT  /admin/users/{id}/role  grant or revoke instructor/researcher/admin
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .. import model_registry, models, predictions, schemas, training_jobs
from ..auth import ROLES, require_admin
from ..db import get_db
from ..training_data import write_csv

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

def _export_training_data(db: Session) -> int:
    """Write training_data.csv from real labels (app/training_data.py)."""
    return write_csv(db, training_jobs.DATA_PATH, training_jobs.SEQUENCES_PATH)


def _models_state() -> dict:
    m = model_registry.read_manifest()
    return {"production": m.get("production"), "shadow": m.get("shadow")}


@router.post("/retrain", status_code=202)
def retrain(db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    """Start retraining in the background; poll ``/admin/retrain/jobs/{id}``.

    The new model becomes the shadow model; promote it with
    ``POST /admin/models/{version}/promote`` once the comparison looks right.
    """
    factory = sessionmaker(bind=db.get_bind(), autocommit=False, autoflush=False)
    try:
        job = training_jobs.start(db, admin.id, factory)
    except training_jobs.JobConflict as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return training_jobs.job_out(job)


@router.get("/retrain/status")
def retrain_status(db: Session = Depends(get_db)):
    return {"job": training_jobs.job_out(training_jobs.latest_job(db)), **_models_state()}


@router.get("/retrain/jobs/{job_id}")
def retrain_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(models.TrainingJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return training_jobs.job_out(job)


@router.get("/models")
def list_models(db: Session = Depends(get_db)):
    m = model_registry.read_manifest()
    shadow = m.get("shadow")
    return {
        "production": m.get("production"),
        "shadow": shadow,
        "previous_production": m.get("previous_production"),
        "versions": m.get("versions", {}),
        "shadow_comparison": predictions.shadow_report(db, shadow) if shadow else None,
    }


def _registry_call(fn, *args) -> dict:
    try:
        fn(*args)
    except model_registry.RegistryError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    model_registry.registry.clear()
    return _models_state()


@router.post("/models/{version}/promote")
def promote_model(version: str, admin: models.User = Depends(require_admin)):
    state = _registry_call(model_registry.promote, version)
    logger.info("Admin %s promoted model %s", admin.id, version)
    return state


class ShadowIn(BaseModel):
    version: str | None


@router.put("/models/shadow")
def set_shadow_model(payload: ShadowIn):
    return _registry_call(model_registry.set_shadow, payload.version)


@router.get("/users", response_model=list[schemas.UserOut])
def list_users(db: Session = Depends(get_db)):
    users = db.execute(select(models.User).order_by(models.User.created_at)).scalars().all()
    return [{"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role} for u in users]


@router.put("/users/{user_id}/role", response_model=schemas.UserOut)
def set_user_role(
    user_id: str,
    payload: schemas.RoleUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_admin),
):
    if payload.role not in ROLES:
        raise HTTPException(status_code=400, detail=f"role must be one of {list(ROLES)}")
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id and payload.role != "admin":
        raise HTTPException(status_code=400, detail="Admins cannot demote themselves")
    user.role = payload.role
    db.commit()
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role}


@router.delete("/users/{user_id}/data")
def delete_user_data(user_id: str, include_account: bool = False, db: Session = Depends(get_db)):
    """Act on a participant's deletion request received by email."""
    from .. import crud

    if db.get(models.User, user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")
    counts = crud.delete_user_data(db, user_id, include_account=include_account)
    db.commit()
    logger.info("Deleted data for user %s (include_account=%s): %s", user_id, include_account, counts)
    return {"deleted": counts, "account_deleted": include_account}
