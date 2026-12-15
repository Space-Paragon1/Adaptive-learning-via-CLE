"""analysis/: power, the preregistered primary analysis and the pilot instrument check."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pilot  # noqa: E402
import power  # noqa: E402
import primary  # noqa: E402
import simulate  # noqa: E402


def test_power_matches_textbook_values():
    # Cohen (1988): d = .5, alpha .05 two-sided, power .8 -> 64 per group.
    assert power.n_per_arm(0.5) == 64
    assert power.n_per_arm(0.8) == 26
    assert power.power_two_sample(0.5, 64) == pytest.approx(0.80, abs=0.01)
    # 30 per arm only detects large effects.
    assert power.min_detectable_d(30) == pytest.approx(0.74, abs=0.01)
    # A pre-test covariate (r = .5) needs about (1 - r^2) as many people.
    assert power.n_per_arm(0.5, r_pre=0.5) == pytest.approx(64 * 0.75, abs=2)
    assert power.power_two_sample(5.0, 30) == 1.0  # scipy's NaN tail handled


def test_simulated_ancova_power_agrees_with_the_formula():
    analytic = power.power_two_sample(0.5, 40, r_pre=0.5)
    assert power.simulated_power(0.5, 40, 0.5, sims=1500) == pytest.approx(analytic, abs=0.05)


def test_primary_recovers_a_simulated_effect_and_flags_synthetic_data():
    df = simulate.simulate(n_per_arm=120, effect=0.8, seed=1)
    res = primary.analyse(df, "control")
    h = res["h1_ancova"]["adaptive"]
    assert h["significant"] and h["estimate"] > 0 and h["ci"][0] > 0
    assert res["normalized_gain"]["adaptive"]["hedges_g"] > 0
    assert any(":" in k for k in res["mixed_effects"])
    assert res["synthetic"] is True
    assert res["n_complete"] < res["n_randomized"]  # attrition simulated


def test_primary_is_null_without_an_effect_most_of_the_time():
    hits = sum(primary.analyse(simulate.simulate(40, 0.0, seed=s), "control")["h1_ancova"]["adaptive"]["significant"]
               for s in range(40))
    assert hits <= 6  # about 5% false positives


def test_three_arms_are_bonferroni_corrected():
    df = simulate.simulate(30, 0.5, arms=("control", "heuristic", "ml"), seed=2)
    res = primary.analyse(df, "control")
    assert res["alpha"] == pytest.approx(0.025) and set(res["h1_ancova"]) == {"heuristic", "ml"}
    assert res["h1_ancova"]["ml"]["ci_level"] == pytest.approx(0.975)
    with pytest.raises(SystemExit):
        primary.analyse(df, "nope")


def test_kr20_and_item_flags():
    rng = np.random.default_rng(0)
    theta = rng.normal(size=400)
    b = np.array([-1, -0.5, 0, 0.5, 1, 1.5])
    m = (rng.random((400, 6)) < 1 / (1 + np.exp(-(theta[:, None] - b)))).astype(int)
    assert 0.3 < pilot.kr20(m) < 0.8
    assert pilot.kr20(np.ones((10, 6), int)) is None  # no variance
    m[:, 0] = 1  # everyone gets item 1 right
    flags = pilot.item_stats(m)[0]["flags"]
    assert "too easy" in flags


def test_pilot_check_on_simulated_participants():
    res = pilot.check(simulate.simulate(30, 0.5, seed=3))
    assert set(res["tests"]) == {"pretest", "posttest", "retention"}
    assert res["funnel"]["pretest"] == 60 and "form_equivalence" in res
    assert "Pilot instrument check" in pilot.report(res)


def test_clis_run_end_to_end(tmp_path):
    csv = tmp_path / "sim.csv"
    for args in (["simulate.py", "--n", "25", "--out", str(csv)],
                 ["primary.py", str(csv), "--out", str(tmp_path / "p.md")],
                 ["pilot.py", str(csv), "--out", str(tmp_path / "pilot.md")],
                 ["power.py", "--markdown", str(tmp_path / "power.md")]):
        r = subprocess.run([sys.executable, str(ROOT / args[0]), *args[1:]], capture_output=True, text=True,
                           check=False)
        assert r.returncode == 0, r.stderr
    assert "Synthetic data" in (tmp_path / "p.md").read_text()


def test_columns_match_the_backend_export():
    backend = ROOT.parent / "backend"
    sys.path.insert(0, str(backend))
    try:
        from app.study import PARTICIPANT_COLUMNS
    except Exception:  # the backend's dependencies aren't installed in this job
        pytest.skip("backend not importable")
    assert simulate.columns() == PARTICIPANT_COLUMNS


def test_tlx_and_imputed_sensitivity_analysis():
    df = simulate.simulate(n_per_arm=150, effect=0.8, attrition=0.2, seed=4)
    res = primary.analyse(df, "control")
    assert res["tlx"]["adaptive"]["mean"] < res["tlx"]["adaptive"]["control_mean"]
    imp = res["h1_imputed"]
    assert imp["imputed"] == int(df["posttest_score"].isna().sum()) > 0
    # Missing completely at random: the imputed estimate agrees with complete cases.
    assert imp["adaptive"]["estimate"] == pytest.approx(res["h1_ancova"]["adaptive"]["estimate"], abs=0.03)
    assert imp["adaptive"]["p"] < 0.05


def test_pilot_reads_the_test_length_from_the_export_and_12_items_are_reliable_enough():
    df = simulate.simulate(n_per_arm=200, seed=1)
    assert len(pilot.item_columns(df, "pretest")) == simulate.ITEMS == 12
    res = pilot.check(df)
    # docs/study/power_analysis.md: 6 items gave KR-20 of about .55; the pilot plan wants .6+.
    assert res["tests"]["pretest"]["kr20"] > 0.6
    # A shorter export (an older 6-item study) still works.
    short = df.drop(columns=[c for c in df.columns if c.startswith("pretest_q") and int(c[9:]) > 6])
    assert len(pilot.check(short)["tests"]["pretest"]["items"]) == 6
