#!/usr/bin/env python3
"""Simulated participants in the shape of GET /experiments/{id}/participants.csv.

For dry-running the analysis scripts and for their tests. Every row is synthetic
(``participant`` starts with ``sim-``); never mix it with real data.

    python analysis/simulate.py --n 40 --effect 0.5 --out sim.csv
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

ITEMS = 12  # per form, as in backend/app/study_instruments.py
TESTS = ("pretest", "posttest", "retention")


def columns() -> list[str]:
    return (["participant", "variant", "stratum"] + [f"{t}_{f}" for t in TESTS for f in ("form", "score")]
            + ["normalized_gain", "sus", "tlx", "learning_minutes", "submissions", "correct_submissions"]
            + [f"{t}_q{i}" for t in TESTS for i in range(1, ITEMS + 1)])


def simulate(n_per_arm: int = 40, effect: float = 0.5, arms: tuple[str, ...] = ("control", "adaptive"),
             attrition: float = 0.1, seed: int = 0) -> pd.DataFrame:
    """Latent ability -> item responses (Rasch, item difficulties spread over the test).

    ``effect`` is the treatment arms' gain in latent ability (SD units) at post-test.
    """
    rng = np.random.default_rng(seed)
    b = np.linspace(-1.5, 1.5, ITEMS)
    rows = []
    for arm in arms:
        for k in range(n_per_arm):
            theta = rng.normal()
            gain = 0.6 + (effect if arm != arms[0] else 0.0)
            r: dict = {c: None for c in columns()}
            forms = ("A", "B") if rng.random() < 0.5 else ("B", "A")
            r.update(participant=f"sim-{arm}-{k}", variant=arm)
            for test, form, ability in [("pretest", forms[0], theta),
                                        ("posttest", forms[1], theta + gain + rng.normal(0, 0.3)),
                                        ("retention", "C", theta + 0.7 * gain + rng.normal(0, 0.3))]:
                if test != "pretest" and rng.random() < attrition:
                    break
                p = 1 / (1 + np.exp(-(ability - b)))
                q = (rng.random(ITEMS) < p).astype(int)
                r[f"{test}_form"] = form
                r[f"{test}_score"] = round(q.mean(), 4)
                for i, v in enumerate(q, start=1):
                    r[f"{test}_q{i}"] = int(v)
            pre = r["pretest_score"]
            r["stratum"] = "pretest_low" if pre < 0.5 else "pretest_high"
            if r["posttest_score"] is not None and pre < 1:
                post = r["posttest_score"]
                r["normalized_gain"] = (post - pre) / (1 - pre) if post >= pre else (post - pre) / pre
            r["sus"] = float(np.clip(rng.normal(72, 12), 0, 100))
            r["tlx"] = float(np.clip(rng.normal(55 - (8 * effect if arm != arms[0] else 0), 15), 0, 100))
            r["learning_minutes"] = float(np.round(rng.uniform(20, 35), 2))
            rows.append(r)
    return pd.DataFrame(rows, columns=columns())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=40, help="participants per arm")
    ap.add_argument("--effect", type=float, default=0.5)
    ap.add_argument("--arms", default="control,adaptive")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    simulate(a.n, a.effect, tuple(a.arms.split(",")), seed=a.seed).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
