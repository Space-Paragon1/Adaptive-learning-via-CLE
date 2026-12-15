"""Load models as plain JSON, so a browser can run them (on-device privacy mode).

``export`` turns a trained scikit-learn model into a small JSON document, and
``predict`` evaluates that document in pure Python. The browser's evaluator
(frontend/src/lib/onDevice.ts) does exactly what ``predict`` does; tests check
``predict`` against scikit-learn, and the browser against fixtures made here.

Supported, as ml/train.py deploys them:

* ``GradientBoostingRegressor`` (squared error): ``init + lr * sum(trees)``
* ``RandomForestRegressor`` / ``DecisionTreeRegressor``: the mean of the trees
* ``Ridge`` / ``LinearRegression``, optionally after a ``StandardScaler`` in a pipeline

A tree is five parallel arrays: ``f`` (feature index, -1 at a leaf), ``t``
(threshold), ``l`` / ``r`` (child indexes) and ``v`` (leaf value). scikit-learn
compares features as float32 (``x <= threshold`` goes left); both evaluators do too.
"""

from __future__ import annotations

from typing import Any

import numpy as np

FORMAT = "alt-portable-model/1"


class Unsupported(ValueError):
    pass


def _tree(est: Any) -> dict:
    t = est.tree_
    leaf = t.children_left == -1
    return {
        "f": [int(x) if not is_leaf else -1 for x, is_leaf in zip(t.feature, leaf, strict=True)],
        "t": [float(x) if not is_leaf else 0.0 for x, is_leaf in zip(t.threshold, leaf, strict=True)],
        "l": [int(x) for x in t.children_left],
        "r": [int(x) for x in t.children_right],
        "v": [float(x) for x in t.value[:, 0, 0]],
    }


def _linear(model: Any, n: int, scaler: Any = None) -> dict:
    coef = np.asarray(model.coef_, dtype=float).reshape(-1)
    if coef.shape[0] != n:
        raise Unsupported("a linear model must have one output")
    mean = np.zeros(n) if scaler is None or scaler.mean_ is None else np.asarray(scaler.mean_, dtype=float)
    scale = np.ones(n) if scaler is None or scaler.scale_ is None else np.asarray(scaler.scale_, dtype=float)
    return {"kind": "linear", "mean": mean.tolist(), "scale": scale.tolist(), "coef": coef.tolist(),
            "intercept": float(np.asarray(model.intercept_).reshape(-1)[0])}


def export(model: Any, feature_names: list[str]) -> dict:
    """The model as JSON, or ``Unsupported`` if this kind of model can't be exported."""
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression, Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeRegressor

    n = len(feature_names)
    if getattr(model, "n_features_in_", n) != n:
        raise Unsupported("the model and its feature names disagree")
    body: dict
    if isinstance(model, GradientBoostingRegressor):
        if model.loss != "squared_error":
            raise Unsupported("only squared-error gradient boosting is supported")
        init = model.init_
        if init == "zero":
            base = 0.0
        elif hasattr(init, "constant_"):
            base = float(np.asarray(init.constant_).reshape(-1)[0])
        else:
            raise Unsupported("gradient boosting needs a constant initial estimate")
        body = {"kind": "boosting", "base": base, "rate": float(model.learning_rate),
                "trees": [_tree(e) for e in model.estimators_[:, 0]]}
    elif isinstance(model, RandomForestRegressor):
        body = {"kind": "forest", "trees": [_tree(e) for e in model.estimators_]}
    elif isinstance(model, DecisionTreeRegressor):
        body = {"kind": "forest", "trees": [_tree(model)]}
    elif isinstance(model, Ridge | LinearRegression):
        body = _linear(model, n)
    elif isinstance(model, Pipeline):
        steps = [s for _, s in model.steps if s is not None and s != "passthrough"]
        if len(steps) == 2 and isinstance(steps[0], StandardScaler) and isinstance(steps[1], Ridge | LinearRegression):
            body = _linear(steps[1], n, steps[0])
        elif len(steps) == 1:
            return export(steps[0], feature_names)
        else:
            raise Unsupported("only StandardScaler + a linear model is supported in a pipeline")
    else:
        raise Unsupported(f"{type(model).__name__} can't be exported")
    return {"format": FORMAT, "feature_names": list(feature_names), **body}


def _f32(x: float) -> float:
    return float(np.float32(x))


def _tree_value(tree: dict, x: list[float]) -> float:
    i = 0
    f, t, left, right = tree["f"], tree["t"], tree["l"], tree["r"]
    while f[i] >= 0:
        i = left[i] if _f32(x[f[i]]) <= t[i] else right[i]
    return float(tree["v"][i])


def predict(doc: dict, features: dict[str, float]) -> float:
    """The model's output for one feature dict (missing features are 0)."""
    x = [float(features.get(name, 0.0)) for name in doc["feature_names"]]
    kind = doc["kind"]
    if kind == "boosting":
        return doc["base"] + doc["rate"] * sum(_tree_value(t, x) for t in doc["trees"])
    if kind == "forest":
        return sum(_tree_value(t, x) for t in doc["trees"]) / len(doc["trees"])
    if kind == "linear":
        return doc["intercept"] + sum(
            c * (xi - m) / (s if s != 0 else 1.0)
            for c, xi, m, s in zip(doc["coef"], x, doc["mean"], doc["scale"], strict=True)
        )
    raise Unsupported(f"unknown model kind {kind}")
