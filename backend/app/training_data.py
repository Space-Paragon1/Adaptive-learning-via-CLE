"""Training rows: one per self-report label, with the model's input features.

The features are built by app/load_features.py at the moment the label's
window ends, exactly as a live estimate at that moment would see them.
Used by ``POST /admin/retrain`` and ``ml/export_training_data.py``.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .features import SessionWindows
from .labels import all_labels
from .load_features import FEATURE_COLUMNS, LoadFeatures

logger = logging.getLogger(__name__)

META_COLUMNS = ["participant", "session_id", "ts_ms", "window_ms", "source"]
TARGET_COLUMNS = ["effort", "effort_label"]
COLUMNS = [*META_COLUMNS, *FEATURE_COLUMNS, *TARGET_COLUMNS]


def build_rows(db: Session) -> list[dict]:
    """``participant`` is the user id (the session id for anonymous sessions), for
    leave-one-participant-out evaluation. ``effort`` is 0..1 (app/labels.py);
    ``effort_label`` is the same on the 1-7 scale ml/train.py fits.
    """
    labels = all_labels(db)
    if not labels:
        return []
    owner = dict(db.execute(
        select(models.Session.id, models.Session.user_id)
        .where(models.Session.id.in_({lb.session_id for lb in labels}))
    ).tuples().all())
    lf = LoadFeatures(db)
    rows: list[dict] = []
    windows: SessionWindows | None = None
    for lbl in labels:
        try:
            if windows is None or windows.session_id != lbl.session_id:
                windows = SessionWindows(db, lbl.session_id)  # labels are sorted by session
            uid = owner.get(lbl.session_id)
            row: dict = {"participant": uid or lbl.session_id, "session_id": lbl.session_id,
                         "ts_ms": lbl.ts_ms, "window_ms": lbl.window_ms, "source": lbl.source}
            row.update(lf.from_windows(windows, uid, lbl.ts_ms))
            row.update(effort=round(lbl.effort, 4), effort_label=round(1 + 6 * lbl.effort, 3))
            rows.append(row)
        except Exception:
            logger.exception("Skipping a label in session %s: could not build its features", lbl.session_id)
    return rows


def write_csv(db: Session, path: Path | str) -> int:
    """Write the training rows to ``path``; returns the row count (nothing is written for 0)."""
    rows = build_rows(db)
    if not rows:
        return 0
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
