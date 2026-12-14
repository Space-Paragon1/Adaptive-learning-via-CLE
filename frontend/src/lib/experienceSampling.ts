/**
 * Experience sampling: when to ask for a Paas mental-effort rating, and what
 * stretch of time the rating describes (backend/app/labels.py).
 *
 * - every ~3 minutes while the learner is working (not while idle),
 * - after each solved problem, unless a prompt was answered very recently,
 * - whenever the learner chooses to rate.
 *
 * A rating describes the time since the previous prompt, clamped to 1-3 min,
 * and ends when the prompt *appeared*, not when it was answered.
 */

export const PROBE_INTERVAL_MS = 180_000;
export const MIN_GAP_MS = 60_000;
export const ACTIVE_WITHIN_MS = 30_000;
export const MIN_WINDOW_MS = 60_000;
export const MAX_WINDOW_MS = 180_000;
/** An unanswered prompt closes itself after this long and is recorded as skipped. */
export const PROMPT_TIMEOUT_MS = 60_000;

export type ProbeTrigger = "timer" | "after_problem" | "manual";

/** Paas (1992) 9-point mental-effort scale. */
export const PAAS_LABELS = [
  "Very, very low mental effort",
  "Very low mental effort",
  "Low mental effort",
  "Rather low mental effort",
  "Neither low nor high mental effort",
  "Rather high mental effort",
  "High mental effort",
  "Very high mental effort",
  "Very, very high mental effort",
] as const;

export class ProbeScheduler {
  private lastPromptAt: number;
  private lastActivityAt: number | null = null;

  constructor(startedAt: number) {
    this.lastPromptAt = startedAt;
  }

  activity(now: number): void {
    this.lastActivityAt = now;
  }

  /** Time for the periodic prompt: 3 min since the last one, and working right now. */
  dueTimer(now: number): boolean {
    return (
      now - this.lastPromptAt >= PROBE_INTERVAL_MS &&
      this.lastActivityAt !== null &&
      now - this.lastActivityAt <= ACTIVE_WITHIN_MS
    );
  }

  /** Prompt after a solved problem unless the last prompt was under a minute ago. */
  dueAfterProblem(now: number): boolean {
    return now - this.lastPromptAt >= MIN_GAP_MS;
  }

  /** Record that a prompt appeared now; returns the window (ms) its rating describes. */
  prompted(now: number): number {
    const covers = Math.min(MAX_WINDOW_MS, Math.max(MIN_WINDOW_MS, now - this.lastPromptAt));
    this.lastPromptAt = now;
    return covers;
  }
}
