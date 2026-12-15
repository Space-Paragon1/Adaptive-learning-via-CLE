#!/usr/bin/env python3
"""Instrument check for the pilot (docs/study/pilot_plan.md), on the participants export.

    python analysis/pilot.py participants.csv [--out report.md]

Per test occasion: n, mean, floor and ceiling rates, KR-20 reliability; per item:
difficulty (proportion correct) and corrected item-total point-biserial; form
equivalence (forms A and B are counterbalanced between pre- and post-test, so
their pre-test means should match); completion funnel; SUS; learning time.

Items are flagged when difficulty is below .20 or above .90 (too hard / too easy to
tell learners apart) or their corrected item-total correlation is below .20.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
from scipy import stats

TESTS = ("pretest", "posttest", "retention")


def item_columns(df: pd.DataFrame, test: str) -> list[str]:
    """``<test>_q1``, ``<test>_q2``, ... as present in the export (the test length can change)."""
    cols = [c for c in df.columns if c.startswith(f"{test}_q") and c[len(test) + 2:].isdigit()]
    return sorted(cols, key=lambda c: int(c[len(test) + 2:]))


def kr20(items: np.ndarray) -> float | None:
    """Kuder-Richardson 20 for a persons x items 0/1 matrix."""
    n, k = items.shape
    if n < 3 or k < 2:
        return None
    total_var = items.sum(axis=1).var(ddof=1)
    if total_var == 0:
        return None
    p = items.mean(axis=0)
    return float(k / (k - 1) * (1 - (p * (1 - p)).sum() / total_var))


def item_stats(items: np.ndarray) -> list[dict]:
    out = []
    total = items.sum(axis=1)
    for j in range(items.shape[1]):
        rest = total - items[:, j]
        r = None
        if items[:, j].std() > 0 and rest.std() > 0:
            r = float(np.corrcoef(items[:, j], rest)[0, 1])
        p = float(items[:, j].mean())
        flags = [f for f, bad in [("too hard", p < 0.2), ("too easy", p > 0.9),
                                  ("low discrimination", r is not None and r < 0.2)] if bad]
        out.append({"item": j + 1, "difficulty": p, "item_rest_r": r, "flags": flags})
    return out


def check(df: pd.DataFrame) -> dict:
    res: dict = {"n": len(df), "tests": {}}
    for test in TESTS:
        cols = item_columns(df, test)
        taken = df.dropna(subset=cols) if cols else df.iloc[0:0]
        if taken.empty:
            continue
        m = taken[cols].to_numpy(int)
        scores = m.mean(axis=1)
        res["tests"][test] = {
            "n": len(taken), "mean": float(scores.mean()), "sd": float(scores.std(ddof=1)) if len(taken) > 1 else None,
            "floor": float((scores == 0).mean()), "ceiling": float((scores == 1).mean()),
            "kr20": kr20(m), "items": item_stats(m),
            "by_form": {str(f): float(g[f"{test}_score"].mean()) for f, g in taken.groupby(f"{test}_form")},
        }
    pre = df.dropna(subset=["pretest_score"])
    a = pre.loc[pre["pretest_form"] == "A", "pretest_score"].to_numpy(float)
    b = pre.loc[pre["pretest_form"] == "B", "pretest_score"].to_numpy(float)
    if len(a) > 1 and len(b) > 1:
        res["form_equivalence"] = {"A_mean": float(a.mean()), "B_mean": float(b.mean()),
                                   "welch_p": float(stats.ttest_ind(a, b, equal_var=False).pvalue)}
    res["funnel"] = {t: int(df[f"{t}_score"].notna().sum()) for t in TESTS}
    res["funnel"]["sus"] = int(df["sus"].notna().sum())
    if df["sus"].notna().any():
        res["sus_mean"] = float(df["sus"].mean())
    if df["learning_minutes"].notna().any():
        res["learning_minutes_median"] = float(df["learning_minutes"].median())
    res["flagged_items"] = [f"{t} q{i['item']}: {', '.join(i['flags'])}"
                            for t, v in res["tests"].items() for i in v["items"] if i["flags"]]
    return res


def report(res: dict) -> str:
    lines = ["# Pilot instrument check", "", f"Participants: {res['n']}. Funnel: {res['funnel']}.", ""]
    for t, v in res["tests"].items():
        k = f"{v['kr20']:.2f}" if v["kr20"] is not None else "n/a"
        lines += [f"## {t} (n = {v['n']})", "",
                  f"Mean {v['mean']:.2f}, floor {v['floor']:.0%}, ceiling {v['ceiling']:.0%}, KR-20 {k}; "
                  f"by form {v['by_form']}", "",
                  "| item | difficulty | item-rest r | flags |", "|---|---|---|---|"]
        for i in v["items"]:
            r = f"{i['item_rest_r']:.2f}" if i["item_rest_r"] is not None else "n/a"
            lines.append(f"| q{i['item']} | {i['difficulty']:.2f} | {r} | {', '.join(i['flags'])} |")
        lines.append("")
    if "form_equivalence" in res:
        fe = res["form_equivalence"]
        lines += [f"Form equivalence (pre-test): A {fe['A_mean']:.2f} vs B {fe['B_mean']:.2f}, "
                  f"Welch p = {fe['welch_p']:.3f}.", ""]
    lines += ["Flagged items:", *(f"- {f}" for f in res["flagged_items"] or ["none"]), ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    res = check(pd.read_csv(a.csv))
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
