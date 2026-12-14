"""Model input features: multi-scale windows z-scored against a per-person baseline.

The same code builds the features for training (app/training_data.py, the
admin export and ml/export_training_data.py) and for live estimates
(``/load``, sequencing, the dashboard), so the two can't drift apart.

For a time ``t`` in a session the feature dict holds:

* ``<f>``, ``<f>_60s``, ``<f>_180s``: the raw window features (features.py)
  over the 10 s, 60 s and 3 min before ``t``. The bare 10 s names are what the
  heuristic and older models use, so they keep working.
* ``z_<f>``, ``z_<f>_60s``, ``z_<f>_180s``: the same, compared with how this
  person behaved in their first few active minutes (their *baseline*). Typing
  speed and pauses vary a lot between people; without this a model can learn
  "who is this" instead of "how loaded are they".
* ``baseline_ready``: 1 once the baseline has enough samples, else 0 and
  every ``z_`` feature is 0.

Baseline: features sampled every 10 s while the person was active (an event
in the 10 s before), from the start of their earliest session onward, until
``BASELINE_SAMPLES`` samples (3 active minutes). Only samples at or before
``t`` are used, so an estimate never looks ahead. The baseline describes the
10 s scale; longer windows are put on the same footing first:

* counts and summed durations (errors, idle ms, ...) become a rate per 10 s;
* means and ratios (pause length, gaze on screen, ...) are left as they are,
  and a 0 there means "nothing measured" (no typing, no face): it is left out
  of the baseline and gets a z of 0.

``z = (rate - baseline mean) / max(baseline sd, floor)``, clipped to +-5. The
floor stops a near-constant baseline (no compile errors in the first minutes)
from turning one error into a z of 1000.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .features import WINDOW_MS, SessionWindows

FEATURE_SET = "multiscale_z_v1"

SCALES: tuple[tuple[str, int], ...] = (("", WINDOW_MS), ("_60s", 60_000), ("_180s", 180_000))
LONGEST_MS = max(ms for _, ms in SCALES)

# Summed over the window: compared as a rate per 10 s.
EXTENSIVE = (
    "compile_errors", "runtime_errors", "wrong", "correct", "hint_open", "run_code", "away_events",
    "long_pauses", "idle_ms", "tab_switches", "tab_hidden_ms", "runs_without_change",
    "edit_churn", "edit_reverts", "rereads", "reread_ms",
)
# Averaged over the window; 0 means nothing was measured.
INTENSIVE = (
    "pause_mean_ms", "delete_ratio", "iki_median_ms",
    "face_present", "gaze_on_screen", "gaze_dispersion", "blink_rate", "head_motion",
)
BASE_FEATURES = EXTENSIVE + INTENSIVE

BASELINE_SAMPLES = 18  # 3 active minutes at 10 s steps
MIN_BASELINE = 6  # 1 active minute before z-scores are used
STEP_MS = WINDOW_MS
Z_CLIP = 5.0
# Smallest sd used, in the feature's per-10 s unit.
FLOORS: dict[str, float] = {
    "pause_mean_ms": 100.0, "iki_median_ms": 20.0, "idle_ms": 1000.0, "tab_hidden_ms": 1000.0,
    "reread_ms": 1000.0, "edit_churn": 5.0, "delete_ratio": 0.05, "face_present": 0.05,
    "gaze_on_screen": 0.05, "gaze_dispersion": 0.02, "blink_rate": 2.0, "head_motion": 0.05,
}
DEFAULT_FLOOR = 0.5  # counts
BASELINE_EVENT_LIMIT = 5000

RAW_COLUMNS = [f + sfx for sfx, _ in SCALES for f in BASE_FEATURES]
Z_COLUMNS = ["z_" + c for c in RAW_COLUMNS]
FEATURE_COLUMNS = [*RAW_COLUMNS, *Z_COLUMNS, "baseline_ready"]

Stats = dict[str, tuple[float, float]]


def _per_10s(name: str, value: float, window_ms: int) -> float:
    return value * WINDOW_MS / window_ms if name in EXTENSIVE else value


def multiscale(windows: SessionWindows, t: int) -> dict[str, float]:
    """Raw features over every scale, ending at ``t``."""
    out: dict[str, float] = {}
    for sfx, ms in SCALES:
        feat = windows.features(t, ms)
        for f in BASE_FEATURES:
            out[f + sfx] = float(feat.get(f, 0.0))
    return out


def active_times(event_ts: list[int], limit: int | None = None, step_ms: int = STEP_MS) -> list[int]:
    """Times every ``step_ms`` with an event in the step before, skipping idle gaps."""
    out: list[int] = []
    if not event_ts:
        return out
    t = event_ts[0]
    while t <= event_ts[-1] and (limit is None or len(out) < limit):
        last = bisect_right(event_ts, t) - 1
        if last >= 0 and event_ts[last] > t - step_ms:
            out.append(t)
            t += step_ms
        else:  # jump the gap to the next event
            t = event_ts[bisect_right(event_ts, t)]
    return out


class Baseline:
    """One person's first active minutes: (time, 10 s features) samples."""

    def __init__(self, samples: list[tuple[int, dict]]):
        self.samples = samples[:BASELINE_SAMPLES]
        self._ts = [ts for ts, _ in self.samples]
        self._cache: dict[int, Stats | None] = {}

    def stats(self, t: int) -> Stats | None:
        """Mean and sd of each feature over the samples at or before ``t``."""
        k = bisect_right(self._ts, t)
        if k < MIN_BASELINE:
            return None
        if k not in self._cache:
            stats: Stats = {}
            for f in BASE_FEATURES:
                xs = [float(feat.get(f, 0.0)) for _, feat in self.samples[:k]]
                if f in INTENSIVE:
                    xs = [x for x in xs if x != 0.0]
                if len(xs) < 2:
                    stats[f] = (xs[0] if xs else 0.0, 0.0)
                    continue
                m = sum(xs) / len(xs)
                stats[f] = (m, math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)))
            self._cache[k] = stats
        return self._cache[k]


def zscores(raw: dict[str, float], stats: Stats | None) -> dict[str, float]:
    out = {c: 0.0 for c in Z_COLUMNS}
    out["baseline_ready"] = 0.0
    if stats is None:
        return out
    out["baseline_ready"] = 1.0
    for sfx, ms in SCALES:
        for f in BASE_FEATURES:
            x = raw[f + sfx]
            if f in INTENSIVE and x == 0.0:
                continue
            mean, sd = stats[f]
            z = (_per_10s(f, x, ms) - mean) / max(sd, FLOORS.get(f, DEFAULT_FLOOR))
            out["z_" + f + sfx] = round(max(-Z_CLIP, min(Z_CLIP, z)), 4)
    return out


def load_baseline(db: Session, user_id: str | None, session_id: str) -> Baseline:
    """The baseline of a session's owner (two queries), or of the session if it has none."""
    E, W, S = models.Event, models.WebcamFeature, models.Session
    if user_id is None:
        ev_q = select(E).where(E.session_id == session_id)
    else:
        ev_q = select(E).join(S, S.id == E.session_id).where(S.user_id == user_id)
    events = list(db.execute(ev_q.order_by(E.ts_ms).limit(BASELINE_EVENT_LIMIT)).scalars())
    if not events:
        return Baseline([])
    lo, hi = events[0].ts_ms, events[-1].ts_ms
    wc_q = select(W).where(W.ts_ms >= lo - WINDOW_MS, W.ts_ms <= hi)
    wc_q = (wc_q.where(W.session_id == session_id) if user_id is None
            else wc_q.join(S, S.id == W.session_id).where(S.user_id == user_id))
    webcam = list(db.execute(wc_q).scalars())
    # Sessions don't overlap in time, so one timeline serves them all; the
    # window code never looks past 10 s here.
    w = SessionWindows.from_rows(session_id, events, webcam)
    return Baseline([(t, w.features(t)) for t in active_times(w._event_ts, BASELINE_SAMPLES)])


class LoadFeatures:
    """Builds model inputs, loading each person's baseline once."""

    def __init__(self, db: Session):
        self.db = db
        self._baselines: dict[str, Baseline] = {}

    def baseline(self, user_id: str | None, session_id: str) -> Baseline:
        key = f"u:{user_id}" if user_id is not None else f"s:{session_id}"
        if key not in self._baselines:
            self._baselines[key] = load_baseline(self.db, user_id, session_id)
        return self._baselines[key]

    def from_windows(self, windows: SessionWindows, user_id: str | None, t: int) -> dict[str, float]:
        raw = multiscale(windows, t)
        return {**raw, **zscores(raw, self.baseline(user_id, windows.session_id).stats(t))}

    def at(self, session_id: str, user_id: str | None, t: int) -> dict[str, float]:
        """Features ending at ``t``, loading only the rows the longest window needs."""
        w = SessionWindows(self.db, session_id, since_ms=t - LONGEST_MS, until_ms=t)
        return self.from_windows(w, user_id, t)


def featurizer(db: Session) -> Callable[[SessionWindows, str | None, int], dict[str, float]]:
    return LoadFeatures(db).from_windows
