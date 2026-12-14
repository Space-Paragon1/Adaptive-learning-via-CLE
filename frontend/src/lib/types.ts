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
  hints: { id: string; text: string; level: number }[];
  test_cases: { input: unknown[]; expected: unknown }[];
  concepts: string[];
  /** Objective-anchor trial: when "Move on" is allowed (server time), and the server clock then. */
  move_on_at_ms?: number | null;
  server_now_ms?: number | null;
}

export interface ProblemListItem {
  id: string;
  title: string;
  difficulty: number;
  category: string;
}

export interface SubmissionResult {
  correct: boolean;
  tests_passed: number;
  tests_total: number;
  hidden_passed?: number;
  hidden_total?: number;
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
}
