"""Effort labels on one scale.

Two kinds of self-report exist:

* ``EffortLabel``: the original manual 1-7 slider. It describes an unknown
  stretch of time, so it keeps the 10 s live window it was always used with.
* ``EffortProbe``: experience sampling, a Paas (1992) 1-9 mental-effort rating
  that describes the ``window_ms`` (60-180 s) before the prompt appeared.

Both are mapped to 0..1 (lowest to highest effort) so they can be pooled.
Skipped probes are not labels.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .features import WINDOW_MS


@dataclass(frozen=True)
class Label:
    session_id: str
    ts_ms: int        # end of the window the label describes (server time)
    window_ms: int
    effort: float     # 0..1
    source: str       # "slider_1_7" | "paas_1_9"
    trigger: str | None = None


def normalize(rating: int, scale_max: int) -> float:
    return (rating - 1) / (scale_max - 1)


def all_labels(db: Session) -> list[Label]:
    """Every label, sorted by session and time (2 queries)."""
    out = [
        Label(r.session_id, r.ts_ms, WINDOW_MS, normalize(r.rating_1_7, 7), "slider_1_7")
        for r in db.execute(select(models.EffortLabel)).scalars()
    ]
    out += [
        Label(p.session_id, p.ts_ms, p.window_ms, normalize(p.rating_1_9, 9), "paas_1_9", p.trigger)
        for p in db.execute(select(models.EffortProbe).where(models.EffortProbe.rating_1_9.is_not(None))).scalars()
        if p.rating_1_9 is not None
    ]
    out.sort(key=lambda lb: (lb.session_id, lb.ts_ms))
    return out
