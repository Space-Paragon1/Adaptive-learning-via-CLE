// Types and formatting for the instructor hotspots view (GET /instructor/hotspots).

export interface HotspotReason {
  code: "overload" | "unsolved" | "attempts" | "hints" | "error";
  text: string;
  suggest: string;
}

export interface Hotspot {
  problem_id: string;
  title: string;
  skill: string | null;
  difficulty: number | null;
  learners: number;
  overload_rate: number | null;
  high_share: number | null;
  solve_rate: number | null;
  median_attempts: number | null;
  hint_rate: number;
  median_minutes: number | null;
  top_error: { type: string; count: number; share: number } | null;
  item_types: Record<string, number>;
  reasons: HotspotReason[];
}

export interface HotspotReport {
  min_learners: number;
  days: number | null;
  sessions: number;
  withheld_items: number;
  thresholds: { overload_share: number; min_samples: number; step_s: number };
  problems: Hotspot[];
}

export function pct(x: number | null | undefined): string {
  return x == null ? "—" : `${Math.round(x * 100)}%`;
}

/** Severity band for the overload bar, from the share of learners overloaded. */
export function severity(rate: number | null): "high" | "medium" | "low" | "none" {
  if (rate == null) return "none";
  if (rate >= 0.4) return "high";
  if (rate >= 0.2) return "medium";
  return "low";
}

/** The one-line headline an instructor reads first, e.g. "Maximum of Two overloads 60% of learners". */
export function headline(h: Hotspot): string {
  if (h.overload_rate != null && h.overload_rate > 0) {
    return `${h.title} overloads ${pct(h.overload_rate)} of learners`;
  }
  if (h.reasons.length) return `${h.title}: ${h.reasons[0].text}`;
  return `${h.title}: no problems detected`;
}

/** Items with at least one reason, in the server's order (worst first). */
export function flagged(report: HotspotReport): Hotspot[] {
  return report.problems.filter((p) => p.reasons.length > 0);
}
