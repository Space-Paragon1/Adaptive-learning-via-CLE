/** Types and pure helpers for the researcher dashboard (backend/app/research.py, app/study.py). */

export interface ExperimentSummary {
  id: string;
  name: string;
  active: boolean;
  study: boolean;
  participants: number;
  config?: { study?: { anchor_pairs?: number } };
  created_at: string | null;
}

export interface StudyOutcome {
  pretest_n: number;
  pretest_mean: number | null;
  posttest_n: number;
  posttest_mean: number | null;
  normalized_gain_n: number;
  normalized_gain_mean: number | null;
  normalized_gain_ci95: [number, number] | null;
  sus_n: number;
  sus_mean: number | null;
  tlx_n?: number;
  tlx_mean?: number | null;
  retention_n: number;
  retention_mean: number | null;
}

export interface ArmResult {
  participants: number;
  sessions: number;
  exposures: number;
  total_submissions: number;
  correct_submissions: number;
  study?: StudyOutcome;
}

export type PretestVerdict = "equivalent" | "adjust_for_pretest" | "not_equivalent" | "not_enough_data";

export interface Balance {
  participants: Record<string, number>;
  expected_share: Record<string, number>;
  srm_p_value: number | null;
  srm_suspected: boolean;
  strata: Record<string, Record<string, number>>;
  pretest: Record<string, { n: number; mean: number | null }>;
  pretest_max_smd: { arms: [string, string]; g: number } | null;
  pretest_verdict: PretestVerdict;
}

export interface ExperimentResults {
  experiment_id: string;
  variants: Record<string, ArmResult>;
  balance: Balance | null;
}

export interface ProblemLoadCell {
  samples: number;
  learners: number;
  mean_load: number;
  high_share: number;
}

export interface ProblemLoad {
  step_s: number;
  columns: string[];
  sessions: number;
  problems: { problem_id: string; title: string; difficulty: number | null; cells: Record<string, ProblemLoadCell> }[];
}

export const VERDICT_TEXT: Record<PretestVerdict, string> = {
  equivalent: "Arms are equivalent on the pre-test.",
  adjust_for_pretest: "Small pre-test difference: include the pre-test as a covariate.",
  not_equivalent: "Arms differ on the pre-test: comparisons between them are not reliable.",
  not_enough_data: "Not enough pre-tests yet to compare the arms.",
};

/** "42%" from a 0-1 fraction; "–" for missing values. */
export function pct(x: number | null | undefined, digits = 0): string {
  return x == null ? "–" : `${(x * 100).toFixed(digits)}%`;
}

/** "0.31 [0.12, 0.50]" for a mean with its 95% CI. */
export function withCi(mean: number | null, ci: [number, number] | null): string {
  if (mean == null) return "–";
  const m = mean.toFixed(2);
  return ci ? `${m} [${ci[0].toFixed(2)}, ${ci[1].toFixed(2)}]` : m;
}

/**
 * Heatmap fill for a 0-1 value: green (low) through amber to red (high).
 * Lightness stays dark enough for white text at every value.
 */
export function heatColor(value: number): string {
  const v = Math.min(1, Math.max(0, value));
  const hue = Math.round(130 - 130 * v); // 130 green → 0 red
  // 27% lightness keeps white text at 4.5:1 or more across the whole scale (WCAG AA).
  return `hsl(${hue} 65% 27%)`;
}

export interface PairedResult {
  n: number;
  mean_diff: number | null;
  dz: number | null;
  p_value: number | null;
  share_hard_higher: number | null;
  auc?: number | null;
}

export interface AnchorValidity {
  participants: number;
  trials: { easy: number; hard: number };
  timeouts: number;
  load: PairedResult;
  self_report: PairedResult;
}
