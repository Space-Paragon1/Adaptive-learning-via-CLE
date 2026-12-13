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
