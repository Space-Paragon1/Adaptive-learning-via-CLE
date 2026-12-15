# %% [markdown]
# # Reproducing the load-model results from the open dataset
#
# This notebook re-runs the load-model evaluation reported for the Adaptive Load Tutor, from a
# released dataset (`python -m app.cli release --out DIR`, see `docs/open_science/`).
#
# 1. Check the release against its `MANIFEST.json` checksums.
# 2. Describe the participants and the self-report labels.
# 3. Score each candidate model with **leave-one-participant-out** cross-validation (grouped
#    10-fold above 40 people), with 95% participant-bootstrap intervals.
# 4. **Ablation**: telemetry only vs telemetry plus webcam.
#
# Everything is seeded (`ml/train_config.yaml`), so the same release gives the same numbers.
#
# Run it as a script (`python ml/reproduce.py RELEASE_DIR`) or open `ml/reproduce.ipynb`
# (generated from this file by `ml/make_notebook.py`). Without a release, `--demo` builds a
# small **synthetic** release so the pipeline can be checked. Never report numbers from it.

# %%
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

try:
    ML_DIR = Path(__file__).resolve().parent
except NameError:  # running as a notebook from ml/
    ML_DIR = Path.cwd()
sys.path.insert(0, str(ML_DIR))

from evaluation import splits  # noqa: E402
from train import NON_FEATURE_COLS, build_models, data_source, evaluate, feature_sets, load_config  # noqa: E402

# %% [markdown]
# ## Settings
#
# `RELEASE_DIR` (or the first argument) is the release folder. `N_BOOT` sets the bootstrap
# resamples (1000 in the paper; fewer for a quick check).


# %%
def demo_release(out: Path, participants: int = 12, labels_each: int = 15, seed: int = 7) -> Path:
    """A small synthetic release in the real format. For checking the pipeline only."""
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(participants):
        bias = rng.normal(0, 0.5)  # people differ in how they rate effort
        for k in range(labels_each):
            load = rng.uniform(0, 1)
            cam = rng.random() < 0.7
            rows.append({
                "participant": f"P{p:02d}", "session": f"S{p:02d}", "ts_ms": k * 60_000, "window_ms": 10_000,
                "source": "synthetic",
                "compile_errors": rng.poisson(3 * load), "wrong": rng.poisson(2 * load),
                "pause_mean_ms": rng.normal(800 + 1500 * load, 200), "delete_ratio": rng.beta(1 + 4 * load, 5),
                "idle_ms": rng.exponential(2000 + 6000 * load),
                "face_present": 1.0 if cam else None, "blink_rate": rng.normal(0.3 - 0.1 * load, 0.05) if cam else None,
                "effort_label": float(np.clip(1 + 6 * load + bias + rng.normal(0, 0.7), 1, 7)),
            })
    out.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df["effort"] = (df["effort_label"] - 1) / 6
    df.to_csv(out / "windows.csv", index=False)
    files = {"windows.csv": {"rows": len(df), "columns": list(df.columns),
                             "sha256": hashlib.sha256((out / "windows.csv").read_bytes()).hexdigest()}}
    (out / "MANIFEST.json").write_text(json.dumps({"name": "SYNTHETIC demo release", "files": files}, indent=2))
    return out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("release", nargs="?", default=os.environ.get("RELEASE_DIR"))
    ap.add_argument("--demo", action="store_true", help="build and use a small synthetic release")
    ap.add_argument("--n-boot", type=int, default=int(os.environ.get("N_BOOT", 1000)))
    ap.add_argument("--out", default=None, help="write results.json here")
    in_notebook = "ipykernel" in sys.modules
    return ap.parse_args([] if in_notebook and argv is None else argv)


# %% [markdown]
# ## 1. Load and verify the release


# %%
def load_release(release: Path) -> tuple[dict, pd.DataFrame]:
    manifest = json.loads((release / "MANIFEST.json").read_text())
    for name, f in manifest["files"].items():
        digest = hashlib.sha256((release / name).read_bytes()).hexdigest()
        if digest != f["sha256"]:
            raise ValueError(f"{name}: checksum mismatch; the release was modified")
    windows = pd.read_csv(release / "windows.csv")
    return manifest, windows


# %% [markdown]
# ## 2. Describe the data


# %%
def describe(windows: pd.DataFrame) -> dict:
    per_person = windows.groupby("participant").size()
    return {
        "participants": int(windows["participant"].nunique()),
        "labels": len(windows),
        "labels_per_participant": {"median": float(per_person.median()), "min": int(per_person.min()),
                                   "max": int(per_person.max())},
        "effort_label": {"mean": round(float(windows["effort_label"].mean()), 3),
                         "sd": round(float(windows["effort_label"].std()), 3)},
        "source": data_source(windows),
    }


# %% [markdown]
# ## 3. Participant-independent evaluation, and 4. the webcam ablation
#
# Missing feature values (webcam numbers for people who did not allow the webcam) are filled
# with 0, which is what the live model sees when the webcam is off.


# %%
def run(windows: pd.DataFrame, n_boot: int) -> dict:
    cfg = load_config()
    y = windows[cfg["target_column"]].to_numpy(dtype=float)
    groups = windows["participant"].astype(str).to_numpy()
    cols = [c for c in windows.columns if c not in NON_FEATURE_COLS and c != "session"]
    X = windows[cols].astype(float).fillna(0.0)
    scheme, folds = splits(len(windows), groups, seed=cfg.get("random_seed", 42))

    def oof(model, columns):
        pred = np.full(len(y), np.nan)
        for tr, te in folds:
            m = model.fit(X.iloc[tr][columns], y[tr])
            pred[te] = m.predict(X.iloc[te][columns])
        return pred

    from sklearn.base import clone
    models = build_models(cfg)
    results = [evaluate(name, oof(clone(m), cols), y, groups, n_boot) for name, m in models.items()]
    best = min(results, key=lambda r: r["mae"])
    ablation = [evaluate(f"{best['model']} / {fs}", oof(clone(models[best["model"]]), c), y, groups, n_boot)
                for fs, c in feature_sets(cols).items()]
    return {"scheme": scheme, "models": results, "best": best["model"], "ablation": ablation}


# %% [markdown]
# ## Results


# %%
def table(rows: list[dict]) -> str:
    def cell(r, k):
        v, ci = r.get(k), r["ci95"].get(k)
        return "n/a" if v is None else f"{v:.3f}" + (f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else "")
    lines = ["| Model | MAE | Pearson r | AUC | ECE |", "|---|---|---|---|---|"]
    lines += [f"| {r['model']} | {cell(r, 'mae')} | {cell(r, 'pearson_r')} | {cell(r, 'auc')} | {cell(r, 'ece')} |"
              for r in rows]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> dict:
    args = parse_args(argv)
    if args.demo:
        import tempfile
        release = demo_release(Path(tempfile.mkdtemp(prefix="demo_release_")))
    elif args.release:
        release = Path(args.release)
    else:
        raise SystemExit("give a release directory (or RELEASE_DIR), or --demo")
    manifest, windows = load_release(release)
    summary = describe(windows)
    print(f"# {manifest.get('name')}\n\n{json.dumps(summary, indent=2)}\n")
    if summary["source"] == "synthetic":
        print("SYNTHETIC DATA: checks the pipeline only. Do not report these numbers.\n")
    res = run(windows, args.n_boot)
    print(f"Evaluation: {res['scheme']}\n\n{table(res['models'])}\n\nAblation ({res['best']}):\n\n"
          f"{table(res['ablation'])}")
    out = {"release": manifest.get("name"), "summary": summary, **res}
    if args.out:
        Path(args.out).write_text(json.dumps(out, indent=2) + "\n")
    return out


# %%
if __name__ == "__main__":
    results = main()
