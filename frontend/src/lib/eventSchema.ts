/**
 * Telemetry event schema, version 3. Mirrors backend/app/event_schema.py,
 * which rejects anything not listed there; GET /events/schema serves it.
 * Keep the two in step and bump the version together.
 */
export const EVENT_SCHEMA_VERSION = 3;

type Mode = "local" | "submit";

export interface EventPayloads {
  session_start: { consent_webcam?: boolean };
  problem_start: { problem_id: string; difficulty?: number };
  keystroke_batch: KeystrokeSummary & { problem_id?: string };
  first_keystroke: { problem_id: string; latency_ms: number };
  run_code: { problem_id: string; code_len: number; mode: Mode; changed_since_last_run?: boolean };
  compile_error: CodeErrorPayload;
  runtime_error: CodeErrorPayload;
  test_fail: { problem_id: string; passed: number; total: number };
  correct_answer: AnswerPayload;
  wrong_answer: AnswerPayload;
  hint_open: { hint_id: string; problem_id?: string };
  effort_rating: { rating_1_7: number };
  consent_webcam_changed: { enabled: boolean };
  idle: { duration_ms: number };
  visibility_change: { state: "hidden" | "visible"; hidden_ms?: number };
  edit_progress: {
    problem_id: string;
    code_len: number;
    edit_distance_from_last: number;
    edit_distance_from_start: number;
  };
  problem_reread: { problem_id: string; via: "pointer" | "scroll"; dwell_ms?: number };
}

export type EventName = keyof EventPayloads;

interface CodeErrorPayload {
  problem_id: string;
  mode: Mode;
  timeout?: boolean;
  /** A JavaScript error class such as "TypeError"; never the message. */
  error_type?: string;
}

interface AnswerPayload {
  problem_id: string;
  tests_passed: number;
  tests_total: number;
}

export interface KeystrokeSummary {
  chars_typed: number;
  deletes: number;
  pause_mean_ms: number;
  iki_count: number;
  iki_mean_ms: number;
  iki_median_ms: number;
  iki_p90_ms: number;
  iki_max_ms: number;
  long_pauses: number;
}
