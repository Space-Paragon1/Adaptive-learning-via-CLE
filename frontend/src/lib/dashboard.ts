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
// Chalkboard load colours (tailwind load.low / medium / high). Dark ink on all of them.
const LOAD_STOPS: [number, number, number][] = [
  [0x9f, 0xd0, 0xea],
  [0xc3, 0xbb, 0xf4],
  [0xf2, 0xb3, 0xc6],
];
export const HEAT_INK = "#1A241C";

const hex = (rgb: number[]) => "#" + rgb.map((c) => Math.round(c).toString(16).padStart(2, "0")).join("").toUpperCase();

/** Cell colour for a 0-1 value: blue (low) through lavender to pink (high), clamped. */
export function heatColor(value: number): string {
  const v = Math.min(1, Math.max(0, Number.isFinite(value) ? value : 0));
  const seg = v < 0.5 ? 0 : 1;
  const t = (v - seg * 0.5) * 2;
  const [a, b] = [LOAD_STOPS[seg], LOAD_STOPS[seg + 1]];
  return hex(a.map((c, k) => c + (b[k] - c) * t));
}

/** Same cut-offs as the gauge: below 0.33 Low, below 0.66 Medium, else High. */
export function loadWord(v: number): "Low" | "Medium" | "High" {
  return v < 0.33 ? "Low" : v < 0.66 ? "Medium" : "High";
}

type CsvValue = string | number | null | undefined;

/** RFC 4180 CSV; cells starting with = + - @ are prefixed so spreadsheets don't run them as formulas. */
export function toCsv(rows: CsvValue[][]): string {
  const cell = (v: CsvValue) => {
    if (v == null) return "";
    let s = String(v);
    if (typeof v === "string" && /^[=+\-@]/.test(s)) s = "'" + s;
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
}

/** Outcomes per arm as CSV rows (header first). */
export function outcomesRows(variants: Record<string, ArmResult>): CsvValue[][] {
  const head = [
    "arm", "participants", "sessions", "submissions", "correct_submissions",
    "pretest_mean", "pretest_n", "posttest_mean", "posttest_n",
    "gain_mean", "gain_ci_low", "gain_ci_high", "gain_n", "tlx_mean", "sus_mean", "retention_mean",
  ];
  return [
    head,
    ...Object.entries(variants).map(([arm, v]) => {
      const s = v.study;
      return [
        arm, v.participants, v.sessions, v.total_submissions, v.correct_submissions,
        s?.pretest_mean, s?.pretest_n, s?.posttest_mean, s?.posttest_n,
        s?.normalized_gain_mean, s?.normalized_gain_ci95?.[0], s?.normalized_gain_ci95?.[1], s?.normalized_gain_n,
        s?.tlx_mean, s?.sus_mean, s?.retention_mean,
      ];
    }),
  ];
}

/** Load per problem and arm as long-format CSV rows (header first). */
export function loadTableRows(data: ProblemLoad): CsvValue[][] {
  const rows: CsvValue[][] = [["problem_id", "title", "difficulty", "arm", "mean_load", "high_share", "learners", "samples"]];
  for (const p of data.problems) {
    for (const c of data.columns) {
      const cell = p.cells[c];
      if (cell) rows.push([p.problem_id, p.title, p.difficulty, c, cell.mean_load, cell.high_share, cell.learners, cell.samples]);
    }
  }
  return rows;
}

/** Save rows as a CSV file in the browser. */
export function downloadCsv(filename: string, rows: CsvValue[][]): void {
  const url = URL.createObjectURL(new Blob([toCsv(rows)], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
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
