"""On-device privacy mode: webcam features never leave the learner's browser.

In this mode the session is created with ``webcam_on_device`` and never with
``consent_webcam``, so ``POST /webcam/batch`` refuses anything for it. The browser
(frontend/src/lib/onDevice.ts) still runs face tracking and computes the load estimate
itself:

1. ``GET /load/{session}?include_features=true`` returns the model's input features as
   the server sees them: telemetry only, so every webcam column is 0. The server's
   own estimate from those features is logged and drives sequencing as usual.
2. The browser fills in the webcam columns (``WEBCAM_COLUMNS``) from its own camera,
   against a baseline it keeps on the device, the same way ``webcam_columns`` here
   does. Fixtures made from this module keep the two in step.
3. It runs the production model, fetched as JSON from ``GET /load/model``
   (app/portable_model.py), or the heuristic if no model is exportable.
4. It shows that estimate to the learner. Nothing computed from the camera is sent,
   including the label: the policy moves the server makes use its own,
   telemetry-only estimate.

**Personalization and federated calibration.** The browser fits a per-learner
calibration ``score' = a * score + b`` to the learner's own effort ratings, shrunk
toward a global calibration, all on the device. Learners can opt in to help improve
the global calibration. Their browser then sends two numbers per model version: how
far their calibration moved from the global one, clipped to ``CLIP`` and with Gaussian
noise added on the device (``POST /load/calibration``). The server keeps the latest
update per learner and publishes only the mean, and only once ``K_MIN`` learners have
contributed (``GET /load/calibration``). This is federated averaging of a two-parameter
model. The noise blurs any single contribution, but at this scale it is not a formal
differential-privacy guarantee.
"""

from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models, portable_model
from .features import compute_features
from .load_features import BASE_FEATURES, SCALES, Baseline, zscores
from .model_registry import registry

logger = logging.getLogger(__name__)

WEBCAM_FEATURES = ("face_present", "gaze_on_screen", "gaze_dispersion", "blink_rate", "head_motion", "away_events")
WEBCAM_RAW = [f + sfx for sfx, _ in SCALES for f in WEBCAM_FEATURES]
WEBCAM_COLUMNS = [*WEBCAM_RAW, *("z_" + c for c in WEBCAM_RAW)]

# Federated calibration.
K_MIN = 5  # learners before the mean is published
CLIP = 0.5  # largest L2 norm of one update (d_slope, d_intercept)
NOISE_SD = 0.1  # Gaussian noise each browser adds to each number before sending
IDENTITY = {"slope": 1.0, "intercept": 0.0}


def _rows(rows: list[dict]) -> list[SimpleNamespace]:
    return [SimpleNamespace(**{"calibrated": None, **r}) for r in rows]


def webcam_window(rows: list[dict], end_ms: int, window_ms: int) -> dict[str, float]:
    """The webcam features over ``(end_ms - window_ms, end_ms]``, as features.py computes them."""
    inside = sorted((r for r in rows if end_ms - window_ms <= r["ts_ms"] <= end_ms), key=lambda r: r["ts_ms"])
    feat = compute_features([], _rows(inside))  # type: ignore[arg-type]  # duck-typed rows
    return {f: float(feat[f]) for f in WEBCAM_FEATURES}


def webcam_columns(rows: list[dict], baseline: list[dict], t: int) -> dict[str, float]:
    """The webcam model columns at ``t``: raw over every scale, and z against ``baseline``.

    ``baseline`` holds the learner's first 10 s webcam windows (``webcam_window``) taken
    while they were active; z-scores need at least ``MIN_BASELINE`` of them.
    """
    raw: dict[str, float] = {}
    for sfx, ms in SCALES:
        w = webcam_window(rows, t, ms)
        for f in BASE_FEATURES:
            raw[f + sfx] = w.get(f, 0.0)
    samples = [(0, {f: s.get(f, 0.0) for f in BASE_FEATURES}) for s in baseline]
    z = zscores(raw, Baseline(samples).stats(0))
    return {**{c: raw[c] for c in WEBCAM_RAW}, **{"z_" + c: z["z_" + c] for c in WEBCAM_RAW}}


# --- the model, as JSON -------------------------------------------------------------------

_exported: dict[str, dict | None] = {}


def production_model() -> dict:
    """``{"version", "model"}``: the production model as JSON, or ``model: None`` (use the heuristic)."""
    try:
        m = registry.production()
    except Exception:
        logger.exception("Failed to load the production model")
        m = None
    if m is None:
        return {"version": "heuristic", "model": None}
    if m.version not in _exported:
        try:
            _exported[m.version] = portable_model.export(m.model, m.feature_names)
        except portable_model.Unsupported as e:
            logger.warning("model %s can't run on the device: %s", m.version, e)
            _exported[m.version] = None
    doc = _exported[m.version]
    return {"version": m.version if doc else "heuristic", "model": doc}


# --- federated calibration -------------------------------------------------------------------


def clip(d_slope: float, d_intercept: float) -> tuple[float, float]:
    norm = math.hypot(d_slope, d_intercept)
    if norm <= CLIP:
        return d_slope, d_intercept
    return d_slope * CLIP / norm, d_intercept * CLIP / norm


def record_update(db: Session, user_id: str, model_version: str, d_slope: float, d_intercept: float) -> None:
    if not (math.isfinite(d_slope) and math.isfinite(d_intercept)):
        raise ValueError("calibration update must be finite")
    # Clipped again here: a modified client can't outweigh anyone else.
    ds, di = clip(d_slope, d_intercept)
    U = models.CalibrationUpdate
    row = db.execute(select(U).where(U.user_id == user_id, U.model_version == model_version)).scalar_one_or_none()
    if row is None:
        db.add(U(user_id=user_id, model_version=model_version, d_slope=ds, d_intercept=di))
    else:
        row.d_slope, row.d_intercept = ds, di
    db.flush()


def global_calibration(db: Session, model_version: str) -> dict:
    """The federated mean for ``model_version`` (identity until ``K_MIN`` learners contributed)."""
    U = models.CalibrationUpdate
    n, ds, di = db.execute(
        select(func.count(U.id), func.avg(U.d_slope), func.avg(U.d_intercept)).where(U.model_version == model_version)
    ).one()
    if n < K_MIN:
        return {**IDENTITY, "contributors": 0, "model_version": model_version}
    return {"slope": round(1.0 + float(ds), 4), "intercept": round(float(di), 4), "contributors": int(n),
            "model_version": model_version}
