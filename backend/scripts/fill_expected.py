"""Authoring tool: fill in missing ``expected`` values in content/problems/*.yaml.

For every test written as just ``- input: [...]`` (no ``expected:`` line), run
the item's reference solution through the real grader harness and insert the
value it returns. The file is edited in place, line by line, so comments and
layout survive.

Only use it on inputs whose correct answer you know the reference gets right:
tests/test_grader.py then checks the reference against *every* test, and the
visible tests (written by hand) are what catch a wrong reference.

    python scripts/fill_expected.py            # fill and write
    python scripts/fill_expected.py --check    # exit 1 if anything is missing
"""

import json
import re
import secrets
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.content import CONTENT_DIR  # noqa: E402
from app.execution import execute_js  # noqa: E402
from app.sequencer import build_script  # noqa: E402

INPUT_LINE = re.compile(r"^(\s*)- input: (.*)$")


def outputs(item: dict, inputs: list) -> list:
    """What the reference solution returns for each input."""
    marker = f"__ALT_RESULT_{secrets.token_hex(8)}__"
    problem = {**item, "test_cases": [{"input": i, "expected": None} for i in inputs]}
    res = execute_js(build_script(problem, item["reference_solution"], marker))
    if marker not in res.stdout:
        raise RuntimeError(f"{item['id']}: reference solution failed: {res.stderr[:300] or res.infra_error}")
    results = json.loads(res.stdout.split(marker, 1)[1])
    out = []
    for i, r in zip(inputs, results, strict=True):
        if "error" in r:
            raise RuntimeError(f"{item['id']}: reference threw on {i}: {r['error']}")
        out.append(json.loads(r["got"]))
    return out


def fill_file(path: Path, write: bool) -> int:
    items = {i["id"]: i for i in yaml.safe_load(path.read_text()) or []}
    lines = path.read_text().splitlines(keepends=True)
    # Which tests lack expected, in file order, per item.
    missing: dict[str, list] = {}
    where: list[tuple[int, str, str]] = []  # (line index, item id, indent)
    current = None
    for n, line in enumerate(lines):
        m = re.match(r"^- id: (\S+)", line)
        if m:
            current = m.group(1)
            continue
        m = INPUT_LINE.match(line)
        if m and current:
            nxt = lines[n + 1] if n + 1 < len(lines) else ""
            if not nxt.strip().startswith("expected:"):
                missing.setdefault(current, []).append(yaml.safe_load(m.group(2)))
                where.append((n, current, m.group(1)))
    if not missing or not write:
        return sum(len(v) for v in missing.values())
    values = {pid: iter(outputs(items[pid], ins)) for pid, ins in missing.items()}
    inserts = [(n, f"{indent}  expected: {json.dumps(next(values[pid]))}\n") for n, pid, indent in where]
    for n, text in reversed(inserts):
        lines.insert(n + 1, text)
    path.write_text("".join(lines))
    return len(inserts)


def main() -> int:
    check = "--check" in sys.argv
    total = 0
    for path in sorted((CONTENT_DIR / "problems").glob("*.yaml")):
        n = fill_file(path, write=not check)
        if n:
            print(f"{path.name}: {'missing' if check else 'filled'} {n}")
        total += n
    if check and total:
        return 1
    print(f"{'missing' if check else 'filled'}: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
