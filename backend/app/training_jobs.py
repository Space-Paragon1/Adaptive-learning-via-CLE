"""Background retraining (POST /admin/retrain).

A job exports the real labels (app/training_data.py), runs ml/train.py in a
subprocess and records the outcome. It runs in a thread with its own database
session, so the request returns at once. ml/train.py registers the new model
as the **shadow** (app/model_registry.py): it isn't served until an admin
promotes it. One job at a time; a job still "running" after STALE_MS (the
worker was restarted mid-run) is marked failed.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import threading
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .settings import settings
from .timestamps import now_ms
from .training_data import write_csv

logger = logging.getLogger(__name__)

MIN_SAMPLES = 10
TIMEOUT_S = 3600
STALE_MS = TIMEOUT_S * 1000 + 600_000
ACTIVE = ("queued", "running")

ML_DIR = settings.ML_DIR
TRAIN_SCRIPT = ML_DIR / "train.py"
DATA_PATH = ML_DIR / "training_data.csv"
SEQUENCES_PATH = ML_DIR / "training_sequences.npz"

_threads: dict[str, threading.Thread] = {}


class JobConflict(RuntimeError):
    pass


def active_job(db: Session) -> models.TrainingJob | None:
    J = models.TrainingJob
    for job in db.execute(select(J).where(J.status.in_(ACTIVE))).scalars():
        if now_ms() - job.created_at_ms > STALE_MS:
            job.status, job.finished_at_ms = "failed", now_ms()
            job.message = "Marked failed: still running long after the time limit (worker restarted?)"
            db.commit()
            continue
        return job
    return None


def latest_job(db: Session) -> models.TrainingJob | None:
    J = models.TrainingJob
    return db.execute(select(J).order_by(J.created_at_ms.desc()).limit(1)).scalar_one_or_none()


def run_training() -> tuple[int, str]:
    """Run ml/train.py; (exit code, output tail). Separate so tests can stand in for it."""
    result = subprocess.run(  # noqa: S603 - fixed argument list
        [sys.executable, str(TRAIN_SCRIPT)],
        capture_output=True, text=True, timeout=TIMEOUT_S, cwd=str(ML_DIR), check=False,
        env={**os.environ, "ML_ARTIFACTS_DIR": str(settings.ml_artifacts_dir),
             "TRAINING_DATA_PATH": str(DATA_PATH), "TRAINING_SEQUENCES_PATH": str(SEQUENCES_PATH)},
    )
    return result.returncode, (result.stdout[-1500:] + ("\n" + result.stderr[-1500:] if result.returncode else ""))


def _finish(db: Session, job: models.TrainingJob, status: str, message: str, version: str | None = None) -> None:
    job.status, job.message, job.model_version, job.finished_at_ms = status, message, version, now_ms()
    db.commit()


def run(job_id: str, session_factory: Callable[[], Session]) -> None:
    with session_factory() as db:
        job = db.get(models.TrainingJob, job_id)
        if job is None:
            return
        job.status = "running"
        db.commit()
        try:
            if not TRAIN_SCRIPT.exists():
                return _finish(db, job, "failed", "Training script not found")
            job.n_samples = write_csv(db, DATA_PATH, SEQUENCES_PATH)
            db.commit()
            if job.n_samples < MIN_SAMPLES:
                return _finish(db, job, "failed", f"Not enough labeled data to retrain (found {job.n_samples} "
                                                  f"samples, need >= {MIN_SAMPLES}). Collect more effort ratings.")
            code, output = run_training()
            if code != 0:
                return _finish(db, job, "failed", f"Training failed:\n{output}")
            m = re.search(r"^MODEL_VERSION=(\S+)$", output, re.M)
            from .ml_inference import reload_model
            reload_model()
            _finish(db, job, "succeeded", output, m.group(1) if m else None)
        except Exception as e:  # recorded on the job; the thread must not die silently
            logger.exception("Training job %s failed", job_id)
            db.rollback()
            _finish(db, job, "failed", f"{type(e).__name__}: {e}")


def start(db: Session, requested_by: str | None, session_factory: Callable[[], Session],
          background: bool = True) -> models.TrainingJob:
    if active_job(db) is not None:
        raise JobConflict("A training job is already running")
    job = models.TrainingJob(status="queued", requested_by=requested_by, created_at_ms=now_ms())
    db.add(job)
    db.commit()
    if background:
        t = threading.Thread(target=run, args=(job.id, session_factory), name=f"train-{job.id[:8]}", daemon=True)
        _threads[job.id] = t
        t.start()
    else:
        run(job.id, session_factory)
        db.refresh(job)
    return job


def job_out(job: models.TrainingJob | None) -> dict | None:
    if job is None:
        return None
    return {"id": job.id, "status": job.status, "created_at_ms": job.created_at_ms,
            "finished_at_ms": job.finished_at_ms, "n_samples": job.n_samples,
            "model_version": job.model_version, "message": job.message}
