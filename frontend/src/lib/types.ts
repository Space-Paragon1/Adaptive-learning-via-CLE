export interface WebcamFeature {
  ts_ms: number;
  face_present: number;
  gaze_on_screen: number;
  gaze_dispersion: number;
  blink_rate: number;
  head_motion: number;
  away_events: number;
  /** Frames processed in this window, and the frame rate achieved. */
  frames?: number;
  fps?: number;
  /** Whether the blink baseline is calibrated (blink_rate is 0 until it is). */
  calibrated?: boolean;
}

export interface Problem {
  id: string;
  title: string;
  description: string;
  difficulty: number;
  category: string;
  starter_code: string;
  /** Name of the function (or class) the tests call. */
  function_name: string;
  grader: "function" | "class" | "stack";
  /** Absent on older servers: JavaScript. */
  language?: Language;
  hints: { id: string; text: string; level: number }[];
  test_cases: { input: unknown[]; expected: unknown }[];
  concepts: string[];
  /** Objective-anchor trial: when "Move on" is allowed (server time), and the server clock then. */
  move_on_at_ms?: number | null;
  server_now_ms?: number | null;
}

/** How a problem is presented (backend app/item_types.py), from most to least support. */
export type ItemType = "worked" | "subgoals" | "parsons" | "completion" | "faded" | "full";

export interface ItemView {
  problem_id: string;
  item_type: ItemType;
  /** faded: how many steps are blanked; max_level: how many can be. */
  level: number | null;
  max_level: number;
  /** Share of the solution handed over: 0 (full problem) to 1 (worked example). */
  support: number;
  starter_code: string;
  /** worked / subgoals: the solution, with each step's line range. */
  code: string | null;
  steps: { label: string; start: number; end: number }[] | null;
  /** parsons: the solution's lines, shuffled. */
  lines: ParsonsLine[] | null;
}

export interface ParsonsLine {
  id: string;
  text: string;
  indent: number;
}

/** An instructional move chosen by the server's policy (backend app/policy.py). */
export interface PolicyDecision {
  decision_id: number;
  action: "worked_example" | "parsons" | "subgoals" | "hint" | "harder" | "continue";
  item_type: ItemType | null;
  policy: string;
  propensity: number;
  load_label: string | null;
  mastery: number;
  mastery_band: "low" | "mid" | "high";
  candidates: string[];
}

export type Language = "javascript" | "python";

export interface ProblemListItem {
  id: string;
  title: string;
  difficulty: number;
  category: string;
  language?: Language;
}

export interface SubmissionResult {
  correct: boolean;
  tests_passed: number;
  tests_total: number;
  hidden_passed?: number;
  hidden_total?: number;
  /** Mastery per skill after this submission (0..1). */
  mastery?: Record<string, number>;
  errors: string[];
  error_kind?: "compile" | "runtime" | "timeout" | "wrong" | "infra" | null;
  next_problem_id: string | null;
}

export interface LoadEstimate {
  load_score: number;
  label: string;
  confidence: number;
  recommended_action?: string;
  /** The model that made the estimate ("heuristic" if none is in use). */
  model_version?: string;
  /** Computed in this browser (on-device privacy mode), not by the server. */
  on_device?: boolean;
}
