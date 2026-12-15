"""analysis/paper.py: filling the manuscript's result slots."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import paper  # noqa: E402
import primary  # noqa: E402
import simulate  # noqa: E402

MANUSCRIPT = ROOT.parent / "docs" / "paper" / "manuscript.md"


def _model(source="participants"):
    def row(name, mae):
        return {"model": name, "mae": mae, "pearson_r": 0.41, "auc": 0.72, "ece": 0.08,
                "ci95": {"mae": [mae - 0.1, mae + 0.1], "pearson_r": [0.3, 0.5], "auc": [0.65, 0.79],
                         "ece": [0.05, 0.11]}}
    return {"scheme": "leave_one_participant_out", "best": "GradientBoosting",
            "summary": {"participants": 48, "labels": 912, "source": source},
            "models": [row("GradientBoosting", 1.21), row("Ridge", 1.4)],
            "ablation": [row("GradientBoosting / all", 1.21), row("GradientBoosting / telemetry_only", 1.25),
                         row("GradientBoosting / raw_10s", 1.33)]}


ANCHOR = {"participants": 40, "trials": {"easy": 80, "hard": 80}, "timeouts": 3,
          "load": {"n": 40, "mean_diff": 0.12, "dz": 0.64, "p_value": 0.0004, "share_hard_higher": 0.775, "auc": 0.68},
          "self_report": {"n": 40, "mean_diff": 1.4, "dz": 0.9, "p_value": 0.00001, "share_hard_higher": 0.85}}


@pytest.fixture(scope="module")
def real_like_primary():
    df = simulate.simulate(40, 0.5, seed=3)
    # Not synthetic as far as the check is concerned: rename the simulator's ids.
    df["participant"] = df["participant"].str.replace("sim-", "p-", regex=False)
    return json.loads(json.dumps(primary.analyse(df, "control")))


@pytest.mark.parametrize("p,want", [
    (0.0004, "< .001"), (0.004, "= .004"), (0.0496, "= .05"), (0.21, "= .21"), (1.0, "= 1.00"), (None, "n/a"),
])
def test_p_values_are_apa_style(p, want):
    assert paper.fmt_p(p) == want


def test_numbers_use_a_true_minus_sign():
    assert paper.fmt(-0.123) == "−0.12" and paper.fmt(0.5, signed=True) == "+0.50"


def test_every_slot_in_the_manuscript_is_known():
    slots = set(paper.SLOT.findall(MANUSCRIPT.read_text()))
    assert slots and slots <= paper.known_keys(), sorted(slots - paper.known_keys())


def test_the_manuscript_fills_completely(real_like_primary):
    out, missing = paper.render(MANUSCRIPT.read_text(), real_like_primary, _model(), ANCHOR)
    assert missing == []
    assert "{{" not in out and "[[" not in out
    h1 = real_like_primary["h1_ancova"]["adaptive"]
    assert f"d = {paper.fmt(h1['d'])}" in out
    assert "MAE = 1.21 [1.11, 1.31]" in out
    assert "Removing the webcam features changed MAE by 0.04" in out
    assert "d_z = 0.64, p < .001" in out


def test_missing_inputs_are_marked_not_guessed(real_like_primary):
    out, missing = paper.render(MANUSCRIPT.read_text(), real_like_primary, None, None)
    assert "anchor.load.dz" in missing and "model.mae" in missing
    assert "[[anchor.load.dz: missing]]" in out


def test_cli_refuses_synthetic_data(tmp_path):
    df = simulate.simulate(30, 0.5, seed=1)
    (tmp_path / "p.json").write_text(json.dumps(primary.analyse(df, "control")))
    (tmp_path / "m.json").write_text(json.dumps(_model()))
    out = tmp_path / "out.md"
    args = [str(MANUSCRIPT), "--primary", str(tmp_path / "p.json"), "--model", str(tmp_path / "m.json"),
            "--out", str(out), "--partial"]
    assert paper.main(args) == 2 and not out.exists()
    assert paper.main([*args, "--allow-synthetic"]) == 0
    assert out.read_text().startswith("> **SYNTHETIC NUMBERS")
    # The demo release's model results are synthetic too.
    (tmp_path / "m.json").write_text(json.dumps(_model(source="synthetic")))
    (tmp_path / "p.json").write_text(json.dumps({**json.loads((tmp_path / "p.json").read_text()),
                                                 "synthetic": False}))
    assert paper.main(args) == 2


def test_cli_rejects_unknown_slots_and_reports_missing(tmp_path, real_like_primary):
    doc = tmp_path / "m.md"
    doc.write_text("Effect {{h1.d}} and {{h1.typo}}")
    assert paper.main([str(doc), "--out", str(tmp_path / "o.md")]) == 2
    doc.write_text("Effect {{h1.d}}, anchor {{anchor.load.dz}}")
    (tmp_path / "p.json").write_text(json.dumps(real_like_primary))
    assert paper.main([str(doc), "--primary", str(tmp_path / "p.json"), "--out", str(tmp_path / "o.md")]) == 1
    assert paper.main([str(doc), "--primary", str(tmp_path / "p.json"), "--out", str(tmp_path / "o.md"),
                       "--partial"]) == 0
