#!/usr/bin/env python3
"""Fill the manuscript's result slots from the analysis outputs (docs/paper/).

    python analysis/paper.py docs/paper/manuscript.md \\
        --primary primary.json      # python analysis/primary.py participants.csv --json primary.json
        --model results.json        # python ml/reproduce.py RELEASE_DIR --out results.json
        --anchor anchor.json        # GET /analytics/anchor?experiment_id=...
        --out manuscript.filled.md

Every ``{{key}}`` in the manuscript is replaced by the number it names (see ``KEYS``),
formatted for APA style: p-values without a leading zero (``p = .004``, ``p < .001``).
The input files are what the analyses wrote; numbers are never typed in by hand.

Synthetic inputs (the simulator's or the demo release's) are refused: they check the
pipeline, and must never appear in a paper. ``--allow-synthetic`` renders anyway, with a
banner on top, for checking the template. A slot whose number is unavailable becomes
``[[key: missing]]`` and the exit code is 1, unless ``--partial``.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

SLOT = re.compile(r"\{\{\s*([a-z0-9_.]+)\s*\}\}")
BANNER = ("> **SYNTHETIC NUMBERS: template check only. Never submit or share this file.**\n\n")


def fmt_p(p: float | None) -> str:
    if p is None:
        return "n/a"
    if p < 0.001:
        return "< .001"
    s = f"{p:.3f}" if p < 0.01 else f"{p:.2f}"
    return "= " + s.lstrip("0")


def fmt(x: float | None, digits: int = 2, signed: bool = False) -> str:
    if x is None:
        return "n/a"
    s = f"{x:+.{digits}f}" if signed else f"{x:.{digits}f}"
    return s.replace("-", "−")  # a typographic minus sign


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def _get(d: Any, *path: Any) -> Any:
    for p in path:
        if d is None:
            return None
        if isinstance(d, dict):
            d = d.get(p)
        elif isinstance(d, list) and isinstance(p, int) and -len(d) <= p < len(d):
            d = d[p]
        else:
            return None
    return d


def primary_keys(res: dict, arm: str) -> dict[str, Callable[[], str]]:
    h1 = _get(res, "h1_ancova", arm)
    gain = _get(res, "normalized_gain", arm)
    tlx = _get(res, "tlx", arm)
    mixed = res.get("mixed_effects") or {}
    mi = _get(res, "h1_imputed", arm)
    att = res.get("attrition") or {}
    control = res.get("control")

    def term(time: str, field: str) -> Any:
        return _get(mixed, f"C(time)[T.{time}]:arm[T.{arm}]", field)

    return {
        "n.randomized": lambda: str(res["n_randomized"]),
        "n.complete": lambda: str(res["n_complete"]),
        "h1.estimate": lambda: fmt(h1["estimate"], signed=True),
        "h1.ci_low": lambda: fmt(h1["ci"][0]),
        "h1.ci_high": lambda: fmt(h1["ci"][1]),
        "h1.ci_level": lambda: f"{100 * h1['ci_level']:.0f}%",
        "h1.p": lambda: fmt_p(h1["p"]),
        "h1.d": lambda: fmt(h1["d"]),
        "h1.supported": lambda: "supported" if h1["significant"] else "not supported",
        "h1_mi.estimate": lambda: fmt(mi["estimate"], signed=True),
        "h1_mi.p": lambda: fmt_p(mi["p"]),
        "h1_mi.imputed": lambda: str(res["h1_imputed"]["imputed"]),
        "gain.mean": lambda: fmt(gain["mean"]),
        "gain.control_mean": lambda: fmt(gain["control_mean"]),
        "gain.g": lambda: fmt(gain["hedges_g"]),
        "gain.g_ci_low": lambda: fmt(gain["g_ci95"][0]),
        "gain.g_ci_high": lambda: fmt(gain["g_ci95"][1]),
        "gain.p": lambda: fmt_p(gain["welch_p"]),
        "tlx.mean": lambda: fmt(tlx["mean"], 1),
        "tlx.control_mean": lambda: fmt(tlx["control_mean"], 1),
        "tlx.g": lambda: fmt(tlx["hedges_g"]),
        "tlx.g_ci_low": lambda: fmt(tlx["g_ci95"][0]),
        "tlx.g_ci_high": lambda: fmt(tlx["g_ci95"][1]),
        "tlx.p": lambda: fmt_p(tlx["welch_p"]),
        "h3.post.estimate": lambda: fmt(term("posttest", "estimate"), signed=True),
        "h3.post.p": lambda: fmt_p(term("posttest", "p")),
        "h3.retention.estimate": lambda: fmt(term("retention", "estimate"), signed=True),
        "h3.retention.p": lambda: fmt_p(term("retention", "p")),
        "attrition.overall": lambda: pct(att["overall"]),
        "attrition.differential": lambda: pct(att["differential"]),
        "attrition.arm": lambda: pct(att["arms"][arm]["attrition"]),
        "attrition.control": lambda: pct(att["arms"][control]["attrition"]),
    }


def model_keys(res: dict) -> dict[str, Callable[[], str]]:
    best = next(r for r in res["models"] if r["model"] == res["best"])
    abl = {r["model"].split(" / ", 1)[1]: r for r in res.get("ablation", [])}

    def metric(r: dict, k: str) -> str:
        return fmt(r[k])

    def ci(r: dict, k: str, i: int) -> str:
        return fmt(r["ci95"][k][i])

    out: dict[str, Callable[[], str]] = {
        "model.scheme": lambda: res["scheme"].replace("_", "-"),
        "model.participants": lambda: str(res["summary"]["participants"]),
        "model.labels": lambda: str(res["summary"]["labels"]),
        "model.best": lambda: res["best"],
    }
    for k, name in (("mae", "mae"), ("r", "pearson_r"), ("auc", "auc"), ("ece", "ece")):
        out[f"model.{k}"] = lambda k2=name: metric(best, k2)
        out[f"model.{k}_ci_low"] = lambda k2=name: ci(best, k2, 0)
        out[f"model.{k}_ci_high"] = lambda k2=name: ci(best, k2, 1)
        for fs in ("all", "telemetry_only", "raw_10s"):
            out[f"ablation.{fs}.{k}"] = lambda k2=name, f=fs: metric(abl[f], k2)
    out["ablation.webcam_mae_gain"] = lambda: fmt(abl["telemetry_only"]["mae"] - abl["all"]["mae"])
    out["ablation.multiscale_mae_gain"] = lambda: fmt(abl["raw_10s"]["mae"] - abl["all"]["mae"])
    return out


def anchor_keys(res: dict) -> dict[str, Callable[[], str]]:
    return {
        "anchor.participants": lambda: str(res["participants"]),
        "anchor.load.mean_diff": lambda: fmt(res["load"]["mean_diff"], signed=True),
        "anchor.load.dz": lambda: fmt(res["load"]["dz"]),
        "anchor.load.p": lambda: fmt_p(res["load"]["p_value"]),
        "anchor.load.auc": lambda: fmt(res["load"]["auc"]),
        "anchor.load.share": lambda: pct(res["load"]["share_hard_higher"]),
        "anchor.self.dz": lambda: fmt(res["self_report"]["dz"]),
        "anchor.self.p": lambda: fmt_p(res["self_report"]["p_value"]),
    }


def known_keys() -> set[str]:
    """Every key a manuscript may use (from empty inputs; the values are never called)."""
    model = {"models": [{"model": "m"}], "best": "m", "ablation": []}
    return set(primary_keys({}, "a")) | set(model_keys(model)) | set(anchor_keys({}))


def is_synthetic(primary: dict | None, model: dict | None) -> bool:
    return bool((primary or {}).get("synthetic")) or _get(model, "summary", "source") == "synthetic"


def render(text: str, primary: dict | None, model: dict | None, anchor: dict | None,
           arm: str = "adaptive") -> tuple[str, list[str]]:
    keys: dict[str, Callable[[], str]] = {}
    if primary:
        keys |= primary_keys(primary, arm)
    if model:
        keys |= model_keys(model)
    if anchor:
        keys |= anchor_keys(anchor)
    missing: list[str] = []

    def fill(m: re.Match) -> str:
        key = m.group(1)
        try:
            return keys[key]()
        except (KeyError, TypeError, IndexError, StopIteration):
            missing.append(key)
            return f"[[{key}: missing]]"

    return SLOT.sub(fill, text), missing


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manuscript")
    ap.add_argument("--primary")
    ap.add_argument("--model")
    ap.add_argument("--anchor")
    ap.add_argument("--arm", default="adaptive", help="the treatment arm's name (default: adaptive)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--partial", action="store_true", help="exit 0 even if some slots stay empty")
    ap.add_argument("--allow-synthetic", action="store_true", help="render synthetic numbers, with a banner")
    args = ap.parse_args(argv)

    def load(p: str | None) -> dict | None:
        return json.loads(Path(p).read_text()) if p else None

    primary, model, anchor = load(args.primary), load(args.model), load(args.anchor)
    text = Path(args.manuscript).read_text()
    unknown = sorted(set(SLOT.findall(text)) - known_keys())
    if unknown:
        print(f"unknown slots in the manuscript: {', '.join(unknown)}", file=sys.stderr)
        return 2
    synthetic = is_synthetic(primary, model)
    if synthetic and not args.allow_synthetic:
        print("refusing: the inputs are synthetic (use --allow-synthetic to check the template)", file=sys.stderr)
        return 2
    out, missing = render(text, primary, model, anchor, args.arm)
    Path(args.out).write_text((BANNER if synthetic else "") + out)
    if missing:
        print(f"{len(missing)} slot(s) unfilled: {', '.join(sorted(set(missing)))}", file=sys.stderr)
        return 0 if args.partial else 1
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
