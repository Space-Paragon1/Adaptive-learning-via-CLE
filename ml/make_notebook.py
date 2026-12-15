#!/usr/bin/env python3
"""Build ml/reproduce.ipynb from ml/reproduce.py (``# %%`` cells), so the two never drift.

    python ml/make_notebook.py          # write the notebook
    python ml/make_notebook.py --check  # exit 1 if it is out of date (CI)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC, NB = HERE / "reproduce.py", HERE / "reproduce.ipynb"


def cells(source: str) -> list[dict]:
    out: list[dict] = []
    kind, lines = None, []

    def flush():
        if kind is None:
            return
        body = "\n".join(lines).strip("\n")
        if kind == "markdown":
            body = "\n".join(ln[2:] if ln.startswith("# ") else ln.lstrip("#") for ln in body.splitlines())
        src = [ln + "\n" for ln in body.splitlines()]
        if src:
            src[-1] = src[-1].rstrip("\n")
        cell = {"cell_type": kind, "metadata": {}, "source": src}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        out.append(cell)

    for line in source.splitlines():
        if line.startswith("# %%"):
            flush()
            kind, lines = ("markdown" if "[markdown]" in line else "code"), []
        else:
            lines.append(line)
    flush()
    return out


def notebook() -> str:
    nb = {
        "cells": cells(SRC.read_text()),
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                     "language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    for i, c in enumerate(nb["cells"]):
        c["id"] = f"cell-{i}"
    return json.dumps(nb, indent=1) + "\n"


if __name__ == "__main__":
    text = notebook()
    if "--check" in sys.argv:
        if not NB.exists() or NB.read_text() != text:
            print("ml/reproduce.ipynb is out of date: run python ml/make_notebook.py", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    NB.write_text(text)
    print(f"wrote {NB}")
