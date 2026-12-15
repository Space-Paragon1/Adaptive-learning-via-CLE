#!/usr/bin/env python3
"""Power analysis for the study (docs/study/power_analysis.md is generated from this).

The primary outcome is the post-test score, compared between arms with ANCOVA on the
pre-test (analysis/primary.py). Adjusting for a pre-test that correlates r with the
post-test shrinks the error variance by (1 - r^2), so the same effect needs fewer people
than a plain t-test. Comparisons against one control in a multi-arm study are corrected
with Bonferroni (alpha / number of comparisons).

    python analysis/power.py                 # print the tables
    python analysis/power.py --markdown out.md
"""

from __future__ import annotations

import argparse
import math

import numpy as np
from scipy import stats


def power_two_sample(d: float, n_per_arm: float, alpha: float = 0.05, r_pre: float = 0.0) -> float:
    """Two-sided power of a two-arm comparison (t-test, or ANCOVA when ``r_pre`` > 0)."""
    if n_per_arm < 2:
        return 0.0
    d_eff = d / math.sqrt(1.0 - r_pre ** 2)
    df = 2 * n_per_arm - 2 - (1 if r_pre > 0 else 0)
    nc = d_eff * math.sqrt(n_per_arm / 2.0)
    crit = stats.t.ppf(1 - alpha / 2, df)
    upper = stats.nct.sf(crit, df, nc)
    if not np.isfinite(upper):  # scipy's noncentral t gives NaN far in the tail, where power is 1
        return 1.0 if nc > crit else 0.0
    lower = stats.nct.cdf(-crit, df, nc)
    return float(min(1.0, upper + (lower if np.isfinite(lower) else 0.0)))


def n_per_arm(d: float, power: float = 0.8, alpha: float = 0.05, r_pre: float = 0.0) -> int:
    """Smallest n per arm reaching ``power``."""
    n = 2
    while power_two_sample(d, n, alpha, r_pre) < power:
        n += 1
        if n > 100_000:
            raise ValueError("effect too small")
    return n


def min_detectable_d(n: int, power: float = 0.8, alpha: float = 0.05, r_pre: float = 0.0) -> float:
    lo, hi = 0.01, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if power_two_sample(mid, n, alpha, r_pre) >= power:
            hi = mid
        else:
            lo = mid
    return hi


def simulated_power(d: float, n: int, r_pre: float, alpha: float = 0.05, sims: int = 2000,
                    seed: int = 0) -> float:
    """Monte Carlo check of the ANCOVA power: simulate pre/post scores and fit OLS."""
    rng = np.random.default_rng(seed)
    hits = 0
    arm = np.r_[np.zeros(n), np.ones(n)]
    for _ in range(sims):
        pre = rng.standard_normal(2 * n)
        post = r_pre * pre + math.sqrt(1 - r_pre ** 2) * rng.standard_normal(2 * n) + d * arm
        X = np.column_stack([np.ones(2 * n), arm, pre])
        beta, res, *_ = np.linalg.lstsq(X, post, rcond=None)
        dof = 2 * n - 3
        sigma2 = float(res[0]) / dof
        se = math.sqrt(sigma2 * np.linalg.inv(X.T @ X)[1, 1])
        hits += abs(beta[1] / se) > stats.t.ppf(1 - alpha / 2, dof)
    return hits / sims


def tables(attrition: float = 0.15) -> dict:
    effects = [0.3, 0.4, 0.5, 0.6, 0.8]
    rows = []
    for d in effects:
        row = {"d": d}
        for label, comparisons, r in [("two_arm_ttest", 1, 0.0), ("two_arm_ancova_r0.5", 1, 0.5),
                                      ("three_arm_ancova_r0.5", 2, 0.5)]:
            n = n_per_arm(d, 0.8, 0.05 / comparisons, r)
            row[label] = n
            row[label + "_recruit"] = math.ceil(n / (1 - attrition))
        rows.append(row)
    planned = [{"n_per_arm": n,
                "mdd_two_arm_ttest": min_detectable_d(n),
                "mdd_two_arm_ancova": min_detectable_d(n, r_pre=0.5),
                "mdd_three_arm_ancova": min_detectable_d(n, alpha=0.025, r_pre=0.5),
                "power_d0.5_three_arm_ttest": power_two_sample(0.5, n, 0.025)}
               for n in (20, 30, 45, 60)]
    return {"n_needed": rows, "planned": planned, "attrition": attrition}


def markdown(t: dict) -> str:
    out = ["| d | 2 arms, t-test | 2 arms, ANCOVA (r = .5) | 3 arms, ANCOVA, Bonferroni |",
           "|---|---|---|---|"]
    for r in t["n_needed"]:
        out.append(f"| {r['d']} | {r['two_arm_ttest']} ({r['two_arm_ttest_recruit']}) "
                   f"| {r['two_arm_ancova_r0.5']} ({r['two_arm_ancova_r0.5_recruit']}) "
                   f"| {r['three_arm_ancova_r0.5']} ({r['three_arm_ancova_r0.5_recruit']}) |")
    out += ["", "| n per arm | MDD, 2 arms t-test | MDD, 2 arms ANCOVA | MDD, 3 arms ANCOVA | "
            "power at d = .5, 3 arms t-test |", "|---|---|---|---|---|"]
    for p in t["planned"]:
        out.append(f"| {p['n_per_arm']} | {p['mdd_two_arm_ttest']:.2f} | {p['mdd_two_arm_ancova']:.2f} "
                   f"| {p['mdd_three_arm_ancova']:.2f} | {p['power_d0.5_three_arm_ttest']:.2f} |")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--markdown", help="write the tables to this file")
    ap.add_argument("--attrition", type=float, default=0.15)
    a = ap.parse_args()
    md = markdown(tables(a.attrition))
    print(md)
    if a.markdown:
        with open(a.markdown, "w") as f:
            f.write(md)


if __name__ == "__main__":
    main()
