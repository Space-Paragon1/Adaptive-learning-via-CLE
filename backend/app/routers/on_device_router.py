"""On-device privacy mode (app/on_device.py).

GET  /on-device/model         the production load model as JSON, for the browser to run
GET  /on-device/calibration   the federated calibration for a model version
POST /on-device/calibration   an opt-in, clipped and noised calibration update
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import models, on_device, schemas
from ..auth import require_user
from ..db import get_db
from ..ratelimit import limiter

router = APIRouter(prefix="/on-device", tags=["on-device"])


@router.get("/model")
def model(_: models.User = Depends(require_user)):
    out = on_device.production_model()
    out["webcam_columns"] = on_device.WEBCAM_COLUMNS
    return out


@router.get("/calibration")
def calibration(model_version: str, _: models.User = Depends(require_user), db: Session = Depends(get_db)):
    return on_device.global_calibration(db, model_version)


@router.post("/calibration")
@limiter.limit("10/minute")
def contribute(request: Request, payload: schemas.CalibrationUpdateIn, user: models.User = Depends(require_user),
               db: Session = Depends(get_db)):
    try:
        on_device.record_update(db, user.id, payload.model_version, payload.d_slope, payload.d_intercept)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db.commit()
    return {"ok": True}
