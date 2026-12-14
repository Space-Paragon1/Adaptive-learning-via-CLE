"""
Admin endpoints (admin role required).

POST /admin/retrain          export real DB labels -> CSV -> run ml/train.py -> hot-swap model
GET  /admin/retrain/status   model artifact age
GET  /admin/users            list users and roles
PUT  /admin/users/{id}/role  grant or revoke researcher/admin
"""

import logging
import os
import subprocess
import sys

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import ROLES, require_admin
from ..db import get_db
from ..features import SessionWindows
from ..labels import all_labels
from ..settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

ML_DIR = settings.ML_DIR
TRAIN_SCRIPT = ML_DIR / "train.py"
DATA_PATH = ML_DIR / "training_data.csv"

FEATURE_COLS = [
    "compile_errors", "runtime_errors", "wrong", "correct",
    "hint_open", "run_code", "pause_mean_ms", "delete_ratio",
    "face_present", "gaze_on_screen", "gaze_dispersion",
    "blink_rate", "head_motion", "away_events",
    # Event schema v2; not used by the current model, exported for the next one.
    "iki_median_ms", "long_pauses", "idle_ms", "tab_switches", "tab_hidden_ms", "runs_without_change",
    "edit_churn", "edit_reverts", "rereads", "reread_ms",
]


def _export_training_data(db: Session) -> int:
    """Build training_data.csv from real labels and the feature window each one describes.

    ``effort`` is 0..1 (app/labels.py); ``effort_label`` is the same on the
    1-7 scale the current training script expects.
    """
    labels = all_labels(db)
    if not labels:
        return 0

    rows = []
    windows: SessionWindows | None = None
    for lbl in labels:
        try:
            if windows is None or windows.session_id != lbl.session_id:
                windows = SessionWindows(db, lbl.session_id)
            feat = windows.features(lbl.ts_ms, lbl.window_ms)
            row = {col: feat.get(col, 0.0) for col in FEATURE_COLS}
            row.update(session_id=lbl.session_id, window_ms=lbl.window_ms, source=lbl.source,
                       effort=round(lbl.effort, 4), effort_label=round(1 + 6 * lbl.effort, 3))
            rows.append(row)
        except Exception:
            logger.exception("Skipping a label in session %s: could not build its feature window", lbl.session_id)
            continue

    if not rows:
        return 0

    import csv
    with open(DATA_PATH, "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["session_id", "window_ms", "source", *FEATURE_COLS, "effort", "effort_label"],
        )
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)


@router.post("/retrain")
def retrain(db: Session = Depends(get_db)):
    """
    Export real labeled data from the DB, retrain the ML model, and hot-swap it.
    Runs synchronously — may take 10-30 seconds depending on data size.
    """
    if not TRAIN_SCRIPT.exists():
        raise HTTPException(status_code=500, detail="Training script not found")

    n_samples = _export_training_data(db)
    if n_samples < 10:
        raise HTTPException(
            status_code=400,
            detail=f"Not enough labeled data to retrain (found {n_samples} samples, need >= 10). "
                   "Collect more effort ratings first.",
        )

    result = subprocess.run(
        [sys.executable, str(TRAIN_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ML_DIR),
        env={
            **os.environ,
            "ML_ARTIFACTS_DIR": str(settings.ml_artifacts_dir),
            "TRAINING_DATA_PATH": str(DATA_PATH),
        },
    )

    if result.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail=f"Training failed:\n{result.stderr[-2000:]}",
        )

    # Hot-swap the in-process model
    from ..ml_inference import reload_model
    model, _ = reload_model()

    return {
        "ok": True,
        "samples_used": n_samples,
        "model_loaded": model is not None,
        "stdout_tail": result.stdout[-500:] if result.stdout else "",
    }


@router.get("/retrain/status")
def retrain_status():
    """Check if a trained model artifact exists and when it was last modified."""
    from ..ml_inference import MODEL_PATH
    if not MODEL_PATH.exists():
        return {"model_exists": False, "last_trained": None}
    import datetime
    mtime = MODEL_PATH.stat().st_mtime
    last_trained = datetime.datetime.fromtimestamp(mtime, tz=datetime.UTC).isoformat()
    return {"model_exists": True, "last_trained": last_trained}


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
