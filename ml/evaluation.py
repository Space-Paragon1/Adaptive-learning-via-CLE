"""Evaluation for the load model: participant-independent splits and metrics.

Targets are effort on the 1-7 scale (``effort_label``); the app turns a
prediction into a 0-1 load score as ``(pred - 1) / 6``, and the metrics
judge that score.

* **MAE**, in 1-7 scale points.
* **Pearson r** between prediction and label.
* **AUC**: how well the score separates high-effort labels (above the scale
  midpoint) from low ones (below it); labels exactly at the midpoint are left
  out.
* **ECE** (expected calibration error, for a regression score): predictions
  are put in 10 equal-width bins of the 0-1 score; ECE is the bin-size
  weighted mean of |mean score - mean actual effort|, both on 0-1. A
  well-calibrated score of 0.7 means effort of about 0.7 on average.

Splits keep every participant's rows together (leave-one-participant-out,
or grouped K-fold with many participants), so a score says how the model
does on *new people*. 95% intervals come from a cluster bootstrap over
participants: resampling people, not rows.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import numpy as np
from sklearn.model_selection import GroupKFold, KFold, LeaveOneGroupOut

MIDPOINT = 0.5
LOPO_MAX_GROUPS = 40  # above this, grouped 10-fold instead of one fold per person


def to_unit(y_label: np.ndarray) -> np.ndarray:
    """1-7 effort label (or prediction) to the app's 0-1 scale, clipped."""
    return np.clip((np.asarray(y_label, dtype=float) - 1) / 6, 0, 1)


def auc(score: np.ndarray, effort01: np.ndarray) -> float | None:
    """P(score of a high-effort label > score of a low one), ties count half."""
    score, effort01 = np.asarray(score, float), np.asarray(effort01, float)
    hi, lo = score[effort01 > MIDPOINT], score[effort01 < MIDPOINT]
    if len(hi) == 0 or len(lo) == 0:
        return None
    diff = hi[:, None] - lo[None, :]
    return float(((diff > 0).sum() + 0.5 * (diff == 0).sum()) / diff.size)


def ece(score01: np.ndarray, effort01: np.ndarray, bins: int = 10) -> float:
    score01, effort01 = np.asarray(score01, float), np.asarray(effort01, float)
    idx = np.minimum((score01 * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.sum() * abs(score01[m].mean() - effort01[m].mean())
    return float(total / len(score01))


def pearson(a: np.ndarray, b: np.ndarray) -> float | None:
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def metrics(y_label: np.ndarray, pred_label: np.ndarray) -> dict[str, float | None]:
    y01, p01 = to_unit(y_label), to_unit(pred_label)
    return {
        "mae": float(np.mean(np.abs(np.asarray(y_label, float) - np.asarray(pred_label, float)))),
        "pearson_r": pearson(y_label, pred_label),
        "auc": auc(p01, y01),
        "ece": ece(p01, y01),
    }


def splits(n: int, groups: np.ndarray | None, seed: int = 42) -> tuple[str, list[tuple[np.ndarray, np.ndarray]]]:
    """(scheme name, train/test index pairs)."""
    idx = np.arange(n)
    if groups is None:
        kf = KFold(n_splits=5, shuffle=True, random_state=seed)
        return "kfold_rows (no participant column: NOT participant-independent)", list(kf.split(idx))
    n_groups = len(set(groups))
    if n_groups < 2:
        raise ValueError("Need at least 2 participants for participant-independent evaluation")
    if n_groups <= LOPO_MAX_GROUPS:
        return "leave_one_participant_out", list(LeaveOneGroupOut().split(idx, groups=groups))
    return "group_10fold", list(GroupKFold(n_splits=10).split(idx, groups=groups))


def cv_predict(fit_predict: Callable[[np.ndarray, np.ndarray], np.ndarray], n: int,
               folds: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Out-of-fold predictions; ``fit_predict(train_idx, test_idx)`` returns test predictions."""
    out = np.full(n, np.nan)
    for tr, te in folds:
        out[te] = fit_predict(tr, te)
    return out


def _resample(groups: np.ndarray, rng: np.random.Generator) -> Iterator[np.ndarray]:
    people = np.unique(groups)
    rows = {g: np.flatnonzero(groups == g) for g in people}
    while True:
        yield np.concatenate([rows[g] for g in rng.choice(people, size=len(people), replace=True)])


def bootstrap_ci(y_label: np.ndarray, pred_label: np.ndarray, groups: np.ndarray | None,
                 n_boot: int = 1000, seed: int = 42) -> dict[str, list[float] | None]:
    """95% percentile intervals of each metric, resampling participants (rows if no groups)."""
    rng = np.random.default_rng(seed)
    g = groups if groups is not None else np.arange(len(y_label))
    draws: dict[str, list[float]] = {}
    it = _resample(np.asarray(g), rng)
    for _ in range(n_boot):
        ix = next(it)
        for k, v in metrics(y_label[ix], pred_label[ix]).items():
            if v is not None:
                draws.setdefault(k, []).append(v)
    out: dict[str, list[float] | None] = {}
    for k in ("mae", "pearson_r", "auc", "ece"):
        xs = draws.get(k)
        enough = xs is not None and len(xs) >= n_boot // 2
        out[k] = [float(np.percentile(xs, 2.5)), float(np.percentile(xs, 97.5))] if enough else None
    return out
