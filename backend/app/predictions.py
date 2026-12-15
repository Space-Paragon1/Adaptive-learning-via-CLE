"""Serve a live load estimate and log it with the model version (and shadow)."""

from sqlalchemy.orm import Session

from . import models
from .load_features import LoadFeatures
from .ml_inference import HEURISTIC, Estimate, _heuristic, estimate, shadow_estimate


def serve(db: Session, session_id: str, user_id: str | None, ts_ms: int, context: str,
          use_ml: bool = True) -> Estimate:
    """Estimate load at ``ts_ms`` and add a LoadPrediction row (the caller commits).

    ``use_ml=False`` is the heuristic arm of an experiment: no model and no shadow.
    """
    return serve_with_features(db, session_id, user_id, ts_ms, context, use_ml)[0]


def serve_with_features(db: Session, session_id: str, user_id: str | None, ts_ms: int, context: str,
                        use_ml: bool = True) -> tuple[Estimate, dict]:
    """``serve``, also returning the features the estimate was made from."""
    feat = LoadFeatures(db).at(session_id, user_id, ts_ms)
    est = estimate(feat) if use_ml else _heuristic(feat)
    shadow = shadow_estimate(feat) if use_ml else None
    db.add(models.LoadPrediction(
        session_id=session_id, ts_ms=ts_ms, context=context, model_version=est.model_version,
        load_score=round(est.score, 4), label=est.label,
        shadow_version=shadow[0] if shadow else None,
        shadow_score=round(shadow[1], 4) if shadow else None,
        shadow_label=shadow[2] if shadow else None,
    ))
    return est, feat


__all__ = ["HEURISTIC", "serve", "serve_with_features"]


def shadow_report(db: Session, shadow_version: str, limit: int = 50_000) -> dict:
    """How the shadow model compares with production on the same live moments.

    Agreement and score difference over every logged prediction, and, where a
    Paas rating was given, the error of each model's mean score over the
    rating's window against the rating (both on 0-1).
    """
    from sqlalchemy import select

    from .labels import normalize

    LP, P = models.LoadPrediction, models.EffortProbe
    preds = db.execute(
        select(LP.session_id, LP.ts_ms, LP.load_score, LP.label, LP.shadow_score, LP.shadow_label, LP.model_version)
        .where(LP.shadow_version == shadow_version).order_by(LP.session_id, LP.ts_ms).limit(limit)
    ).all()
    if not preds:
        return {"shadow_version": shadow_version, "predictions": 0}
    by_session: dict[str, list] = {}
    for r in preds:
        by_session.setdefault(r.session_id, []).append(r)
    probes = db.execute(
        select(P.session_id, P.ts_ms, P.window_ms, P.rating_1_9)
        .where(P.session_id.in_(list(by_session)), P.rating_1_9.is_not(None))
    ).all()
    errs: dict[str, list[float]] = {"production": [], "shadow": []}
    for p in probes:
        inside = [r for r in by_session[p.session_id] if p.ts_ms - p.window_ms <= r.ts_ms <= p.ts_ms]
        if not inside or p.rating_1_9 is None:
            continue
        effort = normalize(p.rating_1_9, 9)
        errs["production"].append(abs(sum(r.load_score for r in inside) / len(inside) - effort))
        errs["shadow"].append(abs(sum(r.shadow_score for r in inside) / len(inside) - effort))
    n = len(preds)

    def mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 4) if xs else None
    return {
        "shadow_version": shadow_version,
        "production_versions": sorted({r.model_version for r in preds}),
        "predictions": n,
        "sessions": len(by_session),
        "label_agreement": round(sum(r.label == r.shadow_label for r in preds) / n, 4),
        "mean_abs_score_diff": round(sum(abs(r.load_score - r.shadow_score) for r in preds) / n, 4),
        "rated_windows": len(errs["shadow"]),
        "mae_vs_ratings": {"production": mean(errs["production"]), "shadow": mean(errs["shadow"])},
    }
