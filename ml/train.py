#!/usr/bin/env python3
"""
Train and evaluate the cognitive-load model.

Usage:
    python ml/train.py            # register the new model as the shadow model
    python ml/train.py --promote  # ...or serve it straight away (development)

Reads ``training_data.csv`` (one row per self-report label, from
backend/app/training_data.py) and, when present, ``training_sequences.npz``
(the 3-minute sequence before each label).

1. **Candidates**, each scored by participant-independent cross-validation
   (ml/evaluation.py: leave-one-participant-out; grouped 10-fold above 40 people):
   gradient boosting, random forest and ridge on the window features, and a
   small temporal CNN on the sequences (ml/temporal.py; reported, not deployed).
2. **Metrics** with 95% cluster-bootstrap intervals: MAE, Pearson r, AUC
   (high vs low effort) and expected calibration error.
3. **Ablation** with the best tabular model: telemetry only vs plus webcam,
   and the old 10 s raw features vs the full multi-scale, baseline-z set.
4. The best tabular model (lowest MAE) is refit on all rows and saved, with
   **SHAP** values (tree models) for the features that drive it.

Each run is a new **version** (ml/registry.py): models/<version>/ holds the
model, its feature names, the evaluation report and plots, and manifest.json
registers it as the shadow model (logged next to production, not served) until
an admin promotes it (POST /admin/models/<version>/promote).

**Synthetic data** (generate_synthetic_data.py, ``source == "synthetic"``) is
for smoke tests only: the report is marked ``reportable: false`` and the API
refuses to promote such a model. Mixing synthetic and real rows is an error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import warnings

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.base import clone
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from evaluation import bootstrap_ci, cv_predict, metrics, splits  # noqa: E402
from registry import new_version, register  # noqa: E402
from temporal import TemporalCNN  # noqa: E402

CONFIG_PATH = os.path.join(SCRIPT_DIR, "train_config.yaml")
DATA_PATH = os.environ.get("TRAINING_DATA_PATH", os.path.join(SCRIPT_DIR, "training_data.csv"))
SEQUENCES_PATH = os.environ.get("TRAINING_SEQUENCES_PATH", os.path.join(SCRIPT_DIR, "training_sequences.npz"))
ARTIFACTS_DIR = os.environ.get("ML_ARTIFACTS_DIR", os.path.join(SCRIPT_DIR, "artifacts"))

# Columns of training_data.csv that aren't model inputs (backend/app/training_data.py).
NON_FEATURE_COLS = {"participant", "session_id", "ts_ms", "window_ms", "source", "effort", "effort_label"}
WEBCAM = {"face_present", "gaze_on_screen", "gaze_dispersion", "blink_rate", "head_motion", "away_events"}


def base_name(col: str) -> str:
    """'z_blink_rate_60s' -> 'blink_rate'."""
    return re.sub(r"_(60|180)s$", "", col.removeprefix("z_"))


def feature_sets(cols: list[str]) -> dict[str, list[str]]:
    sets = {
        "all": cols,
        "telemetry_only": [c for c in cols if base_name(c) not in WEBCAM],
        "raw_10s": [c for c in cols if base_name(c) == c and c != "baseline_ready"],
    }
    # Drop sets that are identical to "all" (e.g. old data without multi-scale columns).
    return {k: v for k, v in sets.items() if k == "all" or (v and v != cols)}


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def build_models(cfg: dict) -> dict:
    seed = cfg.get("random_seed", 42)
    gb, rf, ridge = (cfg["models"][k] for k in ("gradient_boosting", "random_forest", "ridge"))
    return {
        "GradientBoosting": GradientBoostingRegressor(random_state=seed, **gb),
        "RandomForest": RandomForestRegressor(random_state=seed, n_jobs=-1, **rf),
        "Ridge": make_pipeline(StandardScaler(), Ridge(**ridge)),
    }


def load_sequences(df: pd.DataFrame) -> tuple[np.ndarray, list[str]] | None:
    """The sequences, if the file exists and lines up with the CSV row for row."""
    if not os.path.exists(SEQUENCES_PATH) or "ts_ms" not in df:
        return None
    data = np.load(SEQUENCES_PATH, allow_pickle=False)
    X = data["X"]
    if len(X) != len(df) or not np.array_equal(data["ts_ms"], df["ts_ms"].to_numpy()):
        print(f"  Ignoring {SEQUENCES_PATH}: it doesn't match the CSV rows.")
        return None
    return X, [str(f) for f in data["features"]]


def evaluate(name, pred, y, groups, n_boot) -> dict:
    m = metrics(y, pred)
    return {"model": name, **{k: None if v is None else round(v, 4) for k, v in m.items()},
            "ci95": {k: None if v is None else [round(x, 4) for x in v]
                     for k, v in bootstrap_ci(y, pred, groups, n_boot=n_boot).items()}}


def _fmt(r: dict) -> str:
    def f(k):
        v, ci = r.get(k), r["ci95"].get(k)
        return "n/a" if v is None else (f"{v:.3f}" + (f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else ""))
    return f"MAE {f('mae')}  r {f('pearson_r')}  AUC {f('auc')}  ECE {f('ece')}"


def data_source(df: pd.DataFrame) -> str:
    """'real' or 'synthetic'; raises on a mix."""
    synthetic = (df["source"] == "synthetic") if "source" in df else pd.Series(False, index=df.index)
    if synthetic.all():
        return "synthetic"
    if synthetic.any():
        raise ValueError("training data mixes synthetic and real rows; train on real data only")
    return "real"


def shap_summary(model, X: pd.DataFrame, plots_dir: str, top: int = 20) -> list[dict] | None:
    """Mean |SHAP| per feature for tree models; None if shap isn't installed or doesn't apply."""
    try:
        import shap
    except ImportError:
        print("  shap not installed: skipping SHAP (pip install shap).")
        return None
    if not hasattr(model, "feature_importances_"):
        return None
    values = shap.TreeExplainer(model).shap_values(X)
    mean_abs = np.abs(values).mean(axis=0)
    order = np.argsort(mean_abs)[::-1][:top]
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        shap.summary_plot(values, X, max_display=top, show=False)
        plt.tight_layout()
        plt.savefig(os.path.join(plots_dir, "shap_summary.png"), dpi=150)
        plt.close()
    except Exception as e:  # plots are a nice-to-have
        print(f"  SHAP plot skipped: {e}")
    return [{"feature": X.columns[i], "mean_abs_shap": round(float(mean_abs[i]), 4)} for i in order]


def plot_calibration(y, pred, path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from evaluation import to_unit
    p, t = to_unit(pred), to_unit(y)
    bins = np.minimum((p * 10).astype(int), 9)
    xs, ys = zip(*[(p[bins == b].mean(), t[bins == b].mean()) for b in range(10) if (bins == b).any()], strict=True)
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], "--", color="grey", label="perfect")
    ax.plot(xs, ys, "o-", label="model (held-out people)")
    ax.set_xlabel("Predicted load score")
    ax.set_ylabel("Mean reported effort (0-1)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Train and evaluate the cognitive-load model.")
    ap.add_argument("--promote", action="store_true", help="serve the new model now instead of as the shadow")
    args = ap.parse_args(argv)
    print("=" * 60)
    print("Adaptive Load Tutor -- training and evaluation")
    print("=" * 60)
    cfg = load_config()
    seed = cfg.get("random_seed", 42)
    target = cfg.get("target_column", "effort_label")
    n_boot = cfg.get("bootstrap", 1000)

    if not os.path.exists(DATA_PATH):
        print(f"ERROR: {DATA_PATH} not found. Run ml/export_training_data.py "
              "(or generate_synthetic_data.py, for smoke tests only).")
        return 1
    df = pd.read_csv(DATA_PATH)
    try:
        source = data_source(df)
    except ValueError as e:
        print(f"ERROR: {e}")
        return 2
    if source == "synthetic":
        print("\n*** SYNTHETIC DATA: smoke test only. Never report these metrics. ***")
    cols = [c for c in df.columns if c not in NON_FEATURE_COLS and c != target]
    y = df[target].to_numpy(dtype=float)
    groups = df["participant"].astype(str).to_numpy() if "participant" in df else None
    scheme, folds = splits(len(df), groups, seed)
    n_people = len(set(groups)) if groups is not None else None
    print(f"\n{len(df)} labels, {n_people or '?'} participants, {len(cols)} features")
    print(f"Evaluation: {scheme} ({len(folds)} folds)\n")
    version = new_version(ARTIFACTS_DIR)
    out_dir = os.path.join(ARTIFACTS_DIR, "models", version)
    plots_dir = os.path.join(out_dir, "plots")
    os.makedirs(plots_dir, exist_ok=True)

    def tabular_preds(model, use_cols):
        X = df[use_cols].to_numpy(dtype=float)
        return cv_predict(lambda tr, te: clone(model).fit(X[tr], y[tr]).predict(X[te]), len(df), folds)

    # 1. Candidates on all features.
    models = build_models(cfg)
    results, preds = {}, {}
    for name, model in models.items():
        preds[name] = tabular_preds(model, cols)
        results[name] = evaluate(name, preds[name], y, groups, n_boot)
        print(f"  {name:<17} {_fmt(results[name])}")

    seqs = load_sequences(df)
    if seqs is not None:
        Xs, _ = seqs
        tcfg = cfg["models"].get("temporal_cnn", {})
        pred = cv_predict(lambda tr, te: TemporalCNN(seed=seed, **tcfg).fit(Xs[tr], y[tr]).predict(Xs[te]),
                          len(df), folds)
        results["TemporalCNN"] = {**evaluate("TemporalCNN", pred, y, groups, n_boot), "deployable": False}
        print(f"  {'TemporalCNN':<17} {_fmt(results['TemporalCNN'])}  (research comparison, not deployed)")

    best = min(models, key=lambda n: results[n]["mae"])
    print(f"\nBest deployable model: {best}")

    # 2. Ablation with the best tabular model.
    ablation = {}
    print("\nAblation:")
    for set_name, use_cols in feature_sets(cols).items():
        pred = preds[best] if set_name == "all" else tabular_preds(models[best], use_cols)
        ablation[set_name] = {"n_features": len(use_cols), **evaluate(best, pred, y, groups, n_boot)}
        print(f"  {set_name:<15} ({len(use_cols):>3} features) {_fmt(ablation[set_name])}")

    # 3. Refit the best on everything and save.
    final = clone(models[best]).fit(df[cols].to_numpy(dtype=float), y)
    joblib.dump(final, os.path.join(out_dir, "model.joblib"))
    with open(os.path.join(out_dir, "feature_names.json"), "w") as f:
        json.dump(cols, f, indent=2)
    shap_top = shap_summary(final, df[cols].astype(float), plots_dir)
    plot_calibration(y, preds[best], os.path.join(plots_dir, "calibration.png"))

    reportable = source == "real" and groups is not None
    report = {
        "model_version": version,
        "data_source": source,
        "reportable": reportable,
        "evaluation": scheme,
        "participant_independent": groups is not None,
        "n_samples": len(df),
        "n_participants": n_people,
        "n_features": len(cols),
        "target": target,
        "best_model": best,
        "results": results,
        "ablation": ablation,
        "shap_top": shap_top,
        "notes": [
            "MAE in 1-7 effort points; AUC separates labels above vs below the scale midpoint;",
            "ECE compares the 0-1 load score with mean 0-1 effort in 10 bins.",
            "Intervals: 95% cluster bootstrap over participants.",
        ],
    }
    with open(os.path.join(out_dir, "evaluation_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    best_m = results[best]
    register(ARTIFACTS_DIR, version, {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "best_model": best, "n_features": len(cols), "n_samples": int(len(df)), "n_participants": n_people,
        "data_source": source, "evaluation": scheme, "reportable": reportable,
        "metrics": {k: best_m[k] for k in ("mae", "pearson_r", "auc", "ece")},
    }, promote=args.promote)
    if shap_top:
        print("\nTop features (mean |SHAP|): " + ", ".join(s["feature"] for s in shap_top[:8]))
    print(f"\nSaved {out_dir}; registered as the {'production' if args.promote else 'shadow'} model.")
    print(f"MODEL_VERSION={version}")
    return 0


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=FutureWarning)
    sys.exit(main())
