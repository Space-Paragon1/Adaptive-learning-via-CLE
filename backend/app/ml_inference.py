"""Load estimation: the production model if one is registered, else the heuristic.

Every estimate carries the version that made it (``heuristic`` when no model
is in use). ``shadow_estimate`` runs the shadow model, if any, on the same
features; app/model_registry.py says which is which.
"""

import logging
from dataclasses import dataclass

from .model_registry import LoadedModel, registry

logger = logging.getLogger(__name__)

HEURISTIC = "heuristic"


@dataclass(frozen=True)
class Estimate:
    score: float
    confidence: float
    label: str
    action: str | None
    model_version: str

    def as_tuple(self) -> tuple[float, float, str, str | None]:
        return self.score, self.confidence, self.label, self.action


def _label(score: float) -> str:
    return "LOW" if score < 0.33 else "MED" if score < 0.66 else "HIGH"


def _action(label: str, f: dict) -> str | None:
    if label == "HIGH" and (f.get("compile_errors", 0) + f.get("wrong", 0)) >= 2:
        return "DECOMPOSE_TASK"
    if label == "HIGH" and f.get("hint_open", 0) >= 2:
        return "WORKED_EXAMPLE"
    if label == "LOW" and f.get("correct", 0) >= 1:
        return "HARDER_NEXT"
    return None


def _model_score(m: LoadedModel, features: dict) -> float:
    raw = float(m.model.predict([[features.get(f, 0.0) for f in m.feature_names]])[0])
    return max(0.0, min(1.0, (raw - 1) / 6))  # 1-7 effort -> 0-1


def _heuristic(features: dict) -> Estimate:
    from .features import heuristic_load_score
    return Estimate(*heuristic_load_score(features), model_version=HEURISTIC)


def estimate(features: dict) -> Estimate:
    """The single load-estimation path: the production model if present, else the heuristic."""
    try:
        m = registry.production()
    except Exception:
        logger.exception("Failed to load the production model; falling back to heuristic")
        m = None
    if m is None:
        return _heuristic(features)
    try:
        score = _model_score(m, features)
    except Exception:
        logger.exception("ML prediction failed; falling back to heuristic")
        return _heuristic(features)
    label = _label(score)
    confidence = 0.70
    if features.get("face_present", 0) > 0.2:
        confidence += 0.10
    if (features.get("compile_errors", 0) + features.get("wrong", 0) + features.get("run_code", 0)) > 0:
        confidence += 0.10
    return Estimate(score, min(0.95, confidence), label, _action(label, features), m.version)


def shadow_estimate(features: dict) -> tuple[str, float, str] | None:
    """(version, score, label) from the shadow model, or None. Never raises."""
    try:
        m = registry.shadow()
        if m is None:
            return None
        score = _model_score(m, features)
        return m.version, score, _label(score)
    except Exception:
        logger.exception("Shadow prediction failed")
        return None


def predict_load(features: dict) -> tuple[float, float, str, str | None]:
    """``estimate`` as a (score, confidence, label, action) tuple."""
    return estimate(features).as_tuple()


def reload_model() -> None:
    """Forget cached models and the manifest; the next estimate re-reads them."""
    registry.clear()
