import type { KeystrokeSummary } from "./eventSchema";

/** No input for this long is reported as an `idle` event, not a typing pause. */
export const IDLE_MS = 30_000;
/** An inter-key interval at least this long counts as a pause to think. */
export const LONG_PAUSE_MS = 2_000;

function quantile(sorted: number[], q: number): number {
  if (sorted.length === 0) return 0;
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

/**
 * Inter-key interval statistics for one batch of edit timestamps.
 *
 * `previousTs` is the last edit before this batch, so the gap across a batch
 * boundary is counted once. Gaps of IDLE_MS or more are left out: they are
 * reported as idle time instead.
 */
export function summarizeKeystrokes(
  times: number[],
  previousTs: number | null,
  chars_typed: number,
  deletes: number,
): KeystrokeSummary {
  const all = previousTs === null ? times : [previousTs, ...times];
  const ikis: number[] = [];
  for (let i = 1; i < all.length; i++) {
    const gap = all[i] - all[i - 1];
    if (gap >= 0 && gap < IDLE_MS) ikis.push(gap);
  }
  const sorted = [...ikis].sort((a, b) => a - b);
  const mean = ikis.length ? ikis.reduce((a, b) => a + b, 0) / ikis.length : 0;
  return {
    chars_typed,
    deletes,
    pause_mean_ms: Math.round(mean),
    iki_count: ikis.length,
    iki_mean_ms: Math.round(mean),
    iki_median_ms: Math.round(quantile(sorted, 0.5)),
    iki_p90_ms: Math.round(quantile(sorted, 0.9)),
    iki_max_ms: sorted.length ? sorted[sorted.length - 1] : 0,
    long_pauses: ikis.filter((g) => g >= LONG_PAUSE_MS).length,
  };
}

/**
 * The JavaScript error class named in an error message ("TypeError: x is not
 * a function" -> "TypeError"). Only the class is kept: messages can quote code.
 */
export function errorTypeOf(message: string | null | undefined): string | undefined {
  if (!message) return undefined;
  const m = /\b([A-Z][A-Za-z]*Error)\b/.exec(message);
  return m ? m[1] : undefined;
}

/**
 * Turns raw activity and visibility signals into idle and tab-switch events.
 * Time is passed in, so it is testable without timers.
 */
export class ActivityTracker {
  private lastActivity: number;
  private hiddenSince: number | null = null;

  constructor(
    now: number,
    private emit: {
      idle: (durationMs: number) => void;
      visibility: (state: "hidden" | "visible", hiddenMs?: number) => void;
    },
    private idleMs = IDLE_MS,
  ) {
    this.lastActivity = now;
  }

  /** Any input: a key, a click, pointer movement, a scroll. */
  activity(now: number) {
    // Time with the tab hidden is reported as hidden time, not idle time.
    if (this.hiddenSince === null) {
      const gap = now - this.lastActivity;
      if (gap >= this.idleMs) this.emit.idle(gap);
    }
    this.lastActivity = now;
  }

  hidden(now: number) {
    if (this.hiddenSince !== null) return;
    const gap = now - this.lastActivity;
    if (gap >= this.idleMs) this.emit.idle(gap);
    this.hiddenSince = now;
    this.emit.visibility("hidden");
  }

  visible(now: number) {
    if (this.hiddenSince === null) return;
    this.emit.visibility("visible", now - this.hiddenSince);
    this.hiddenSince = null;
    this.lastActivity = now;
  }
}

/** Above this many cell updates, edit distance is computed over lines instead of characters. */
export const MAX_CHAR_CELLS = 4_000_000;

function levenshteinSeq<T>(a: T[], b: T[], cost: (x: T) => number): number {
  if (a.length < b.length) [a, b] = [b, a];
  let prev = new Array<number>(b.length + 1);
  let cur = new Array<number>(b.length + 1);
  prev[0] = 0;
  for (let j = 1; j <= b.length; j++) prev[j] = prev[j - 1] + cost(b[j - 1]);
  for (let i = 1; i <= a.length; i++) {
    const ca = cost(a[i - 1]);
    cur[0] = prev[0] + ca;
    for (let j = 1; j <= b.length; j++) {
      const sub = a[i - 1] === b[j - 1] ? 0 : Math.max(ca, cost(b[j - 1]));
      cur[j] = Math.min(prev[j] + ca, cur[j - 1] + cost(b[j - 1]), prev[j - 1] + sub);
    }
    [prev, cur] = [cur, prev];
  }
  return prev[b.length];
}

/**
 * Edit distance between two versions of the code, in characters. Long code
 * falls back to a line-level distance (each changed line counts its length),
 * which keeps the cost bounded on a learner's laptop.
 */
export function editDistance(a: string, b: string): number {
  if (a === b) return 0;
  // Strip the common prefix and suffix: most edits are local.
  let s = 0;
  while (s < a.length && s < b.length && a[s] === b[s]) s++;
  let e = 0;
  while (e < a.length - s && e < b.length - s && a[a.length - 1 - e] === b[b.length - 1 - e]) e++;
  const x = a.slice(s, a.length - e);
  const y = b.slice(s, b.length - e);
  if (x.length * y.length <= MAX_CHAR_CELLS) return levenshteinSeq([...x], [...y], () => 1);
  return levenshteinSeq(x.split("\n"), y.split("\n"), (line) => line.length + 1);
}

/** Looking at the problem text for at least this long counts as re-reading it. */
export const REREAD_MIN_MS = 1_000;

/**
 * Re-reading the problem after starting to code: the pointer resting on the
 * problem text, or the text scrolled back into view. Time is passed in.
 */
export class RereadTracker {
  private pointerSince: number | null = null;
  private wasOutOfView = false;
  active = false;

  constructor(private emit: (via: "pointer" | "scroll", dwellMs?: number) => void) {}

  /** Call on the first keystroke of a problem; reset() for a new problem. */
  start() {
    this.active = true;
  }

  reset() {
    this.active = false;
    this.pointerSince = null;
    this.wasOutOfView = false;
  }

  pointerEnter(now: number) {
    this.pointerSince = now;
  }

  pointerLeave(now: number) {
    if (this.active && this.pointerSince !== null) {
      const dwell = now - this.pointerSince;
      if (dwell >= REREAD_MIN_MS) this.emit("pointer", dwell);
    }
    this.pointerSince = null;
  }

  /** Visibility of the problem text in the viewport, 0..1. */
  visibility(ratio: number) {
    if (ratio < 0.2) {
      this.wasOutOfView = true;
    } else if (ratio >= 0.5 && this.wasOutOfView) {
      this.wasOutOfView = false;
      if (this.active) this.emit("scroll");
    }
  }
}
