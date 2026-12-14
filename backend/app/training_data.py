"""Training rows: one per self-report label, with the model's input features.

The features are built by app/load_features.py at the moment the label's
window ends, exactly as a live estimate at that moment would see them.
Used by ``POST /admin/retrain`` and ``ml/export_training_data.py``.

For the temporal model (ml/temporal.py) each row can also get a *sequence*:
the 10 s features (raw and z-scored) at each of the ``SEQ_STEPS`` 10 s steps
up to the label, oldest first, saved as a .npz next to the CSV.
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
from .load_features import BASE_FEATURES, FEATURE_COLUMNS, STEP_MS, LoadFeatures

logger = logging.getLogger(__name__)

META_COLUMNS = ["participant", "session_id", "ts_ms", "window_ms", "source"]
TARGET_COLUMNS = ["effort", "effort_label"]
COLUMNS = [*META_COLUMNS, *FEATURE_COLUMNS, *TARGET_COLUMNS]
SEQ_STEPS = 18  # 3 minutes
SEQ_FEATURES = [*BASE_FEATURES, *("z_" + f for f in BASE_FEATURES)]


def build_rows(db: Session, sequences: list | None = None) -> list[dict]:
    """``participant`` is the user id (the session id for anonymous sessions), for
    leave-one-participant-out evaluation. ``effort`` is 0..1 (app/labels.py);
    ``effort_label`` is the same on the 1-7 scale ml/train.py fits.
    If ``sequences`` is a list, each row's sequence (SEQ_STEPS x SEQ_FEATURES)
    is appended to it, in row order.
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
            if sequences is not None:
                steps = [lf.from_windows(windows, uid, lbl.ts_ms - k * STEP_MS) for k in range(SEQ_STEPS - 1, -1, -1)]
                sequences.append([[step[f] for f in SEQ_FEATURES] for step in steps])
            rows.append(row)
        except Exception:
            logger.exception("Skipping a label in session %s: could not build its features", lbl.session_id)
    return rows


def write_csv(db: Session, path: Path | str, sequences_path: Path | str | None = None) -> int:
    """Write the training rows to ``path`` (and their sequences to ``sequences_path``).

    Returns the row count; nothing is written for 0.
    """
    seqs: list | None = [] if sequences_path is not None else None
    rows = build_rows(db, seqs)
    if not rows:
        return 0
    if sequences_path is not None:
        import numpy as np
        np.savez_compressed(sequences_path, X=np.asarray(seqs, dtype=np.float32),
                            features=np.asarray(SEQ_FEATURES), participant=np.asarray([r["participant"] for r in rows]),
                            ts_ms=np.asarray([r["ts_ms"] for r in rows], dtype=np.int64))
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
