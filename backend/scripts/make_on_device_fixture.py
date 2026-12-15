"""Write the fixture that keeps the browser's on-device code in step with the server.

    python scripts/make_on_device_fixture.py          # (re)write it
    python scripts/make_on_device_fixture.py --check  # exit 1 if it is out of date

frontend/src/__tests__/onDevice.test.ts checks the browser (frontend/src/lib/onDevice.ts)
against it, and backend/tests/test_on_device.py recomputes every expected value from
app/on_device.py, app/portable_model.py and the heuristic. A change on one side that
the other doesn't make fails a test.

The models are exported once and stored in the fixture, so checking it doesn't depend
on the scikit-learn version.
"""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import on_device, portable_model  # noqa: E402
from app.features import heuristic_load_score  # noqa: E402
from app.load_features import BASE_FEATURES, FEATURE_COLUMNS  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "__tests__" / "fixtures" / "on_device.json"
T0 = 1_700_000_000_000


def _row(rng: random.Random, ts: int) -> dict:
    face = rng.choice([0.0, 0.4, 1.0, 1.0, 1.0])
    return {
        "ts_ms": ts,
        "face_present": face,
        "gaze_on_screen": round(rng.uniform(0, 1), 3) if face else 0.0,
        "gaze_dispersion": round(rng.uniform(0, 0.3), 3) if face else 0.0,
        "blink_rate": round(rng.uniform(5, 30), 2) if face else 0.0,
        "head_motion": round(rng.uniform(0, 0.8), 3),
        "away_events": rng.choice([0, 0, 0, 1, 2]),
        "calibrated": rng.choice([True, True, False, None]),
    }


def webcam_cases(rng: random.Random) -> list[dict]:
    cases = []
    for n_rows, n_base, step in [(0, 0, 2000), (12, 3, 2000), (60, 18, 2500), (150, 10, 1500), (40, 25, 4000)]:
        rows = [_row(rng, T0 + i * step + rng.randint(0, 400)) for i in range(n_rows)]
        baseline = [on_device.webcam_window([_row(rng, T0 + j * 1000 + k * 300) for k in range(4)],
                                            T0 + j * 1000 + 1200, 10_000) for j in range(n_base)]
        t = T0 + n_rows * step
        cases.append({"rows": rows, "baseline": baseline, "t": t,
                      "window_10s": on_device.webcam_window(rows, t, 10_000),
                      "expected": on_device.webcam_columns(rows, baseline, t)})
    return cases


def model_cases(rng: random.Random) -> list[dict]:
    import numpy as np
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    names = ["compile_errors", "wrong", "pause_mean_ms", "face_present", "z_blink_rate_60s", "head_motion_180s"]
    np_rng = np.random.default_rng(7)
    X = np.column_stack([np_rng.poisson(1, 400), np_rng.poisson(0.5, 400), np_rng.gamma(2, 600, 400),
                         np_rng.uniform(0, 1, 400), np_rng.normal(0, 1.5, 400), np_rng.uniform(0, 1, 400)])
    y = 1 + 0.8 * X[:, 0] + 1.2 * X[:, 1] + X[:, 2] / 1500 - X[:, 3] + 0.3 * X[:, 4] + np_rng.normal(0, 0.3, 400)
    out = []
    for m in (GradientBoostingRegressor(n_estimators=25, max_depth=3, random_state=0),
              RandomForestRegressor(n_estimators=8, max_depth=5, random_state=0),
              make_pipeline(StandardScaler(), Ridge(alpha=1.0))):
        m.fit(X, y)
        doc = portable_model.export(m, names)
        inputs = [dict(zip(names, map(float, row), strict=True)) for row in X[:15]]
        # A missing feature counts as 0; exact thresholds test the float32 comparison.
        inputs.append({"wrong": 2.0})
        tree = doc.get("trees", [{}])[0]
        if tree.get("f"):
            inputs.append({names[tree["f"][0]]: tree["t"][0]})
        out.append({"model": doc, "inputs": inputs, "expected": [portable_model.predict(doc, x) for x in inputs]})
    return out


def heuristic_cases(rng: random.Random) -> list[dict]:
    cases = []
    for _ in range(25):
        f = {k: 0.0 for k in BASE_FEATURES}
        f.update({k: float(rng.choice([0, 1, 2, 4])) for k in ("compile_errors", "runtime_errors", "wrong",
                                                              "hint_open", "correct", "away_events", "run_code")})
        f.update({"pause_mean_ms": rng.uniform(0, 4000), "delete_ratio": rng.uniform(0, 0.8),
                  "head_motion": rng.uniform(0, 2.5), "gaze_on_screen": rng.uniform(0, 1),
                  "face_present": rng.choice([0.0, 0.1, 0.9])})
        score, conf, label, action = heuristic_load_score(f)
        cases.append({"features": f, "expected": {"score": score, "confidence": conf, "label": label,
                                                  "action": action}})
    return cases


def build(stored_models: list[dict] | None = None) -> dict:
    """The fixture. With ``stored_models`` (for --check) the models aren't retrained, since
    another scikit-learn version could grow different trees; their outputs are recomputed."""
    rng = random.Random(20261215)  # noqa: S311 - reproducible test data
    webcam = webcam_cases(rng)
    if stored_models is None:
        models = model_cases(rng)
    else:
        models = [{**m, "expected": [portable_model.predict(m["model"], x) for x in m["inputs"]]}
                  for m in stored_models]
    return {
        "webcam_features": list(on_device.WEBCAM_FEATURES),
        "webcam_columns": on_device.WEBCAM_COLUMNS,
        "feature_columns": FEATURE_COLUMNS,
        "webcam": webcam,
        "models": models,
        "heuristic": heuristic_cases(rng),
    }


def main(argv: list[str]) -> int:
    if "--check" in argv:
        old = json.loads(OUT.read_text()) if OUT.exists() else None
        fresh = json.loads(json.dumps(build(old["models"] if old else None), sort_keys=True))
        if old != fresh:
            print(f"{OUT} is out of date; run python scripts/make_on_device_fixture.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(json.dumps(build(), indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
