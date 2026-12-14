import type { ItemType, ParsonsLine } from "./types";

/** The choices offered to the learner, from most to least support. */
export const ITEM_TYPE_LABELS: Record<ItemType, string> = {
  worked: "Worked example",
  subgoals: "Step by step",
  parsons: "Parsons",
  completion: "Completion",
  faded: "Faded",
  full: "Problem",
};

/** Item types that are studied, not submitted. */
export function isStudyOnly(t: ItemType): boolean {
  return t === "worked" || t === "subgoals";
}

/** The code a Parsons arrangement stands for: each line at its own indent. */
export function assembleParsons(lines: ParsonsLine[]): string {
  return lines.map((l) => " ".repeat(l.indent) + l.text).join("\n") + "\n";
}

/** ``lines`` with the line at ``from`` moved to ``to`` (both clamped). A new array. */
export function moveLine<T>(lines: T[], from: number, to: number): T[] {
  if (from < 0 || from >= lines.length) return lines;
  const target = Math.max(0, Math.min(lines.length - 1, to));
  if (target === from) return lines;
  const out = lines.slice();
  const [item] = out.splice(from, 1);
  out.splice(target, 0, item);
  return out;
}

/**
 * Which lines of a walkthrough are visible after ``shown`` steps: everything
 * before the first step (the signature) and every line up to the end of the
 * last shown step. Lines after a later step's end (closing braces) appear with
 * the last step.
 */
export function visibleLineCount(
  steps: { start: number; end: number }[],
  shown: number,
  totalLines: number,
): number {
  if (steps.length === 0 || shown >= steps.length) return totalLines;
  if (shown <= 0) return steps[0].start;
  return steps[shown - 1].end;
}

/** The step index (0-based) a line belongs to, or -1 before the first step. */
export function stepOfLine(steps: { start: number; end: number }[], line: number): number {
  let found = -1;
  steps.forEach((s, i) => {
    if (line >= s.start) found = i;
  });
  return found;
}
