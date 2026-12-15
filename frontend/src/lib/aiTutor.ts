/** The LLM tutor's client side (backend: app/llm_tutor.py, POST /tutor/ask). */
import { ApiError, postJSON } from "./api";

export type TutorKind = "hint" | "explain";

export interface TutorReply {
  response_id: number;
  message: string;
  level: number;
  level_name: "nudge" | "hint" | "step";
  source: "llm" | "fallback";
  concept: string | null;
}

export interface AskInput {
  sessionId: string;
  problemId: string;
  kind: TutorKind;
  code: string;
  errors?: string[];
  question?: string;
  more?: boolean;
}

export const QUESTION_MAX = 500;

/** The request body: trimmed question, errors joined and capped as the API expects. */
export function askBody(a: AskInput) {
  const error = (a.errors ?? []).filter(Boolean).join("\n").slice(0, 4000);
  const question = (a.question ?? "").trim().slice(0, QUESTION_MAX);
  return {
    session_id: a.sessionId,
    problem_id: a.problemId,
    kind: a.kind,
    code: a.code.slice(0, 20000),
    error: error || null,
    question: question || null,
    more: Boolean(a.more),
  };
}

export function askTutor(a: AskInput): Promise<TutorReply> {
  return postJSON("/tutor/ask", askBody(a));
}

export function rateReply(responseId: number, helpful: boolean): Promise<unknown> {
  return postJSON(`/tutor/responses/${responseId}/rating`, { helpful });
}

export const LEVEL_LABEL: Record<TutorReply["level_name"], string> = {
  nudge: "Nudge",
  hint: "Hint",
  step: "Next step",
};

/** What to tell the learner when a request fails. */
export function failureText(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 429) return "You've asked a lot in a short time. Try working on it for a bit, then ask again.";
    if (err.status === 403) return "The AI tutor isn't available in this session.";
  }
  return "The tutor couldn't answer just now. Try again in a moment, or use the hints below.";
}

/** Split a reply into plain text and `code` spans, for rendering without HTML injection. */
export function segments(message: string): { text: string; code: boolean }[] {
  const out: { text: string; code: boolean }[] = [];
  const re = /`([^`\n]+)`/g;
  let last = 0;
  for (let m = re.exec(message); m; m = re.exec(message)) {
    if (m.index > last) out.push({ text: message.slice(last, m.index), code: false });
    out.push({ text: m[1], code: true });
    last = m.index + m[0].length;
  }
  if (last < message.length) out.push({ text: message.slice(last), code: false });
  return out;
}
