#!/usr/bin/env python3
"""The preregistered analysis (docs/study/preregistration.md), run on the participants export.

    python analysis/primary.py participants.csv --control control [--out report.md]

Confirmatory (H1): post-test score by arm, adjusted for the pre-test (ANCOVA, OLS):
    posttest ~ arm + pretest_c        (treatment coding, control as reference)
Each non-control arm is tested against control, two-sided, Bonferroni-corrected
alpha = .05 / (arms - 1). Effect sizes are the arm coefficient divided by the pooled
post-test SD. Complete cases (pre- and post-test taken) only.

Secondary:
* normalized learning gain per arm (Marx & Cummings, 2007): Welch t-test and Hedges' g
  with a 95% CI, against control;
* all test occasions in long form, mixed-effects with random intercepts per participant:
    score ~ C(time) * arm + (1 | participant)    (time: pre, post, retention)
  The time x arm interactions are the arms' differential change;
* raw NASA-TLX per arm: Welch t-test and Hedges' g (H4);
* sensitivity: H1 on every randomized participant, missing post-tests multiply imputed
  (20 imputations from post ~ arm + pre with parameter uncertainty; Rubin's rules);
* attrition per arm, overall and differential (to look up in the What Works
  Clearinghouse attrition boundary table).
"""

from __future__ import annotations

import argparse
import json
import math
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats


def hedges_g(a: np.ndarray, b: np.ndarray) -> tuple[float, list[float]]:
    """Hedges' g of a vs b with a normal-approximation 95% CI."""
    na, nb = len(a), len(b)
    sp = math.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    j = 1 - 3 / (4 * (na + nb) - 9)
    g = j * (a.mean() - b.mean()) / sp
    se = math.sqrt((na + nb) / (na * nb) + g ** 2 / (2 * (na + nb)))
    return g, [g - 1.96 * se, g + 1.96 * se]


def welch_and_g(df: pd.DataFrame, col: str, arm: str, control: str) -> dict | None:
    a = df.loc[df["variant"] == arm, col].dropna().to_numpy(float)
    c = df.loc[df["variant"] == control, col].dropna().to_numpy(float)
    if len(a) < 2 or len(c) < 2:
        return None
    g, ci = hedges_g(a, c)
    return {"mean": float(a.mean()), "control_mean": float(c.mean()),
            "welch_p": float(stats.ttest_ind(a, c, equal_var=False).pvalue), "hedges_g": g, "g_ci95": ci}


def imputed_h1(df: pd.DataFrame, control: str, arms: list[str], m: int = 20, seed: int = 0) -> dict:
    """H1 with missing post-tests imputed (normal linear model, proper draws), pooled by Rubin's rules."""
    d = df.dropna(subset=["pretest_score"]).copy()
    d["pretest_c"] = d["pretest_score"] - d["pretest_score"].mean()
    d["arm"] = pd.Categorical(d["variant"], categories=[control, *arms])
    missing = d["posttest_score"].isna()
    if not missing.any():
        return {"imputed": 0}
    rng = np.random.default_rng(seed)
    obs = d[~missing]
    imp_fit = smf.ols("posttest_score ~ arm + pretest_c", data=obs).fit()
    names = imp_fit.params.index
    design = pd.get_dummies(d["arm"], prefix="arm", drop_first=True).astype(float)
    Xall = np.column_stack([np.ones(len(d)), design.to_numpy(), d["pretest_c"].to_numpy()])
    assert Xall.shape[1] == len(names)
    df_resid = imp_fit.df_resid
    est: dict[str, list[float]] = {a: [] for a in arms}
    var: dict[str, list[float]] = {a: [] for a in arms}
    for _ in range(m):
        sigma2 = imp_fit.scale * df_resid / rng.chisquare(df_resid)
        cov = imp_fit.cov_params().to_numpy() * sigma2 / imp_fit.scale
        beta = rng.multivariate_normal(imp_fit.params.to_numpy(), cov)
        filled = d.copy()
        mu = Xall[missing.to_numpy()] @ beta
        filled.loc[missing, "posttest_score"] = mu + rng.normal(0, np.sqrt(sigma2), size=len(mu))
        fit = smf.ols("posttest_score ~ arm + pretest_c", data=filled).fit()
        for a in arms:
            est[a].append(float(fit.params[f"arm[T.{a}]"]))
            var[a].append(float(fit.bse[f"arm[T.{a}]"] ** 2))
    out: dict = {"imputed": int(missing.sum()), "m": m}
    for a in arms:
        qbar, ubar, b = np.mean(est[a]), np.mean(var[a]), np.var(est[a], ddof=1)
        t = ubar + (1 + 1 / m) * b
        dof = (m - 1) * (1 + ubar / ((1 + 1 / m) * b)) ** 2 if b > 0 else 1e9
        p = 2 * stats.t.sf(abs(qbar) / np.sqrt(t), dof)
        out[a] = {"estimate": float(qbar), "se": float(np.sqrt(t)), "p": float(p)}
    return out


def attrition(df: pd.DataFrame, control: str) -> dict:
    out = {}
    for arm, g in df.groupby("variant"):
        out[arm] = {"randomized": len(g), "posttest": int(g["posttest_score"].notna().sum())}
        out[arm]["attrition"] = 1 - out[arm]["posttest"] / out[arm]["randomized"]
    overall = 1 - sum(v["posttest"] for v in out.values()) / sum(v["randomized"] for v in out.values())
    differential = max(abs(v["attrition"] - out[control]["attrition"]) for v in out.values())
    # Look the (overall, differential) pair up in the What Works Clearinghouse attrition
    # boundary table; above 5 points of differential attrition that check matters.
    return {"arms": out, "overall": overall, "differential": differential,
            "check_wwc_boundary": differential > 0.05}


def analyse(df: pd.DataFrame, control: str) -> dict:
    if control not in set(df["variant"]):
        raise SystemExit(f"control arm {control!r} not in the data")
    arms = [a for a in sorted(df["variant"].unique()) if a != control]
    alpha = 0.05 / max(1, len(arms))
    complete = df.dropna(subset=["pretest_score", "posttest_score"]).copy()
    complete["pretest_c"] = complete["pretest_score"] - complete["pretest_score"].mean()
    complete["arm"] = pd.Categorical(complete["variant"], categories=[control, *arms])
    fit = smf.ols("posttest_score ~ arm + pretest_c", data=complete).fit()
    sd_post = complete["posttest_score"].std(ddof=1)
    ci = fit.conf_int(alpha=alpha)
    h1 = {}
    for a in arms:
        term = f"arm[T.{a}]"
        h1[a] = {"estimate": float(fit.params[term]), "ci": [float(x) for x in ci.loc[term]],
                 "ci_level": 1 - alpha, "p": float(fit.pvalues[term]), "significant": bool(fit.pvalues[term] < alpha),
                 "d": float(fit.params[term] / sd_post) if sd_post > 0 else None}

    gains = {a: r for a in arms if (r := welch_and_g(complete, "normalized_gain", a, control))}
    tlx = {a: r for a in arms if (r := welch_and_g(df, "tlx", a, control))}

    long = []
    for _, r in df.iterrows():
        for time in ("pretest", "posttest", "retention"):
            if pd.notna(r[f"{time}_score"]):
                long.append({"participant": r["participant"], "time": time, "variant": r["variant"],
                             "score": float(r[f"{time}_score"])})
    ldf = pd.DataFrame(long)
    ldf["time"] = pd.Categorical(ldf["time"], categories=["pretest", "posttest", "retention"])
    ldf["arm"] = pd.Categorical(ldf["variant"], categories=[control, *arms])
    mixed: dict = {}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m = smf.mixedlm("score ~ C(time) * arm", ldf, groups=ldf["participant"]).fit(reml=True)
        mixed = {k: {"estimate": float(m.params[k]), "p": float(m.pvalues[k])}
                 for k in m.params.index if ":" in k}
        mixed["converged"] = bool(m.converged)
    except (np.linalg.LinAlgError, ValueError) as e:  # too little data, e.g. in a pilot
        mixed = {"error": str(e)}

    return {"n_randomized": len(df), "n_complete": len(complete), "control": control, "alpha": alpha,
            "h1_ancova": h1, "normalized_gain": gains, "tlx": tlx, "mixed_effects": mixed,
            "h1_imputed": imputed_h1(df, control, arms),
            "attrition": attrition(df, control),
            "synthetic": bool(df["participant"].astype(str).str.startswith("sim-").all())}


def report(res: dict) -> str:
    lines = ["# Primary analysis", ""]
    if res["synthetic"]:
        lines += ["**Synthetic data: a dry run, not a result.**", ""]
    lines += [f"Randomized: {res['n_randomized']}; complete cases: {res['n_complete']}; "
              f"control: `{res['control']}`; alpha per comparison: {res['alpha']:.4f}.", "",
              "## H1: post-test by arm, adjusted for pre-test (ANCOVA)", "",
              "| arm | difference (fraction of test) | CI | p | d | significant |", "|---|---|---|---|---|---|"]
    for a, h in res["h1_ancova"].items():
        lines.append(f"| {a} | {h['estimate']:.3f} | [{h['ci'][0]:.3f}, {h['ci'][1]:.3f}] | {h['p']:.4f} "
                     f"| {h['d']:.2f} | {'yes' if h['significant'] else 'no'} |")
    lines += ["", "## Normalized learning gain", "", "| arm | mean | control mean | Welch p | Hedges' g [95% CI] |",
              "|---|---|---|---|---|"]
    for a, g in res["normalized_gain"].items():
        lines.append(f"| {a} | {g['mean']:.3f} | {g['control_mean']:.3f} | {g['welch_p']:.4f} "
                     f"| {g['hedges_g']:.2f} [{g['g_ci95'][0]:.2f}, {g['g_ci95'][1]:.2f}] |")
    lines += ["", "## Workload (raw NASA-TLX)", "", "| arm | mean | control mean | Welch p | Hedges' g [95% CI] |",
              "|---|---|---|---|---|"]
    for a, g in res["tlx"].items():
        lines.append(f"| {a} | {g['mean']:.1f} | {g['control_mean']:.1f} | {g['welch_p']:.4f} "
                     f"| {g['hedges_g']:.2f} [{g['g_ci95'][0]:.2f}, {g['g_ci95'][1]:.2f}] |")
    lines += ["", "## Sensitivity: H1 with missing post-tests imputed", "", "```",
              json.dumps(res["h1_imputed"], indent=2), "```"]
    lines += ["", "## Mixed effects (time x arm)", "", "```", json.dumps(res["mixed_effects"], indent=2), "```",
              "", "## Attrition", "", "```", json.dumps(res["attrition"], indent=2), "```", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--control", default="control")
    ap.add_argument("--out", help="write a markdown report here")
    ap.add_argument("--json", help="write the full results as JSON here")
    a = ap.parse_args()
    res = analyse(pd.read_csv(a.csv), a.control)
    md = report(res)
    print(md)
    if a.out:
        with open(a.out, "w") as f:
            f.write(md)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
