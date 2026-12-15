"use client";

import { useState } from "react";
import {
  askTutor,
  failureText,
  LEVEL_LABEL,
  QUESTION_MAX,
  rateReply,
  segments,
  type TutorKind,
  type TutorReply,
} from "../lib/aiTutor";

/**
 * The LLM tutor (shown only in sessions whose experiment arm turns it on).
 * Mount it with ``key={problemId}`` so each problem starts a fresh conversation.
 */
export default function AiTutorPanel({
  sessionId,
  problemId,
  code,
  errors,
}: {
  sessionId: string;
  problemId: string;
  code: string;
  errors: string[];
}) {
  const [replies, setReplies] = useState<(TutorReply & { rated?: boolean })[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  async function ask(kind: TutorKind, more = false) {
    setBusy(true);
    setFailure(null);
    try {
      const r = await askTutor({ sessionId, problemId, kind, code, errors, question, more });
      setReplies((rs) => [...rs, r]);
      setQuestion("");
    } catch (err) {
      setFailure(failureText(err));
    } finally {
      setBusy(false);
    }
  }

  function rate(id: number, helpful: boolean) {
    setReplies((rs) => rs.map((r) => (r.response_id === id ? { ...r, rated: true } : r)));
    rateReply(id, helpful).catch(() => {});
  }

  const btn =
    "text-xs px-3 py-1.5 rounded-lg transition disabled:opacity-50 bg-sky-700/30 text-sky-300 hover:bg-sky-700/50";

  return (
    <section aria-labelledby="ai-tutor-title" className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 id="ai-tutor-title" className="text-sm font-semibold text-gray-300">
          AI tutor
        </h3>
        <span className="text-[11px] text-gray-400">Guides you; never gives the answer</span>
      </div>

      <div aria-live="polite" className="space-y-2">
        {replies.map((r) => (
          <div
            key={r.response_id}
            data-testid="ai-tutor-reply"
            className="p-3 bg-slate-700/50 rounded-lg border border-slate-600 text-sm text-gray-200"
          >
            <span className="text-xs text-sky-300 font-medium mr-2">{LEVEL_LABEL[r.level_name]}:</span>
            {segments(r.message).map((s, i) =>
              s.code ? (
                <code key={i} className="px-1 rounded bg-slate-900 text-amber-200">
                  {s.text}
                </code>
              ) : (
                <span key={i}>{s.text}</span>
              ),
            )}
            <div className="mt-2 flex items-center gap-2 text-xs text-gray-400">
              {r.rated ? (
                <span>Thanks for the feedback.</span>
              ) : (
                <>
                  <span>Did this help?</span>
                  <button type="button" className="underline hover:text-gray-200" onClick={() => rate(r.response_id, true)}>
                    Yes
                  </button>
                  <button type="button" className="underline hover:text-gray-200" onClick={() => rate(r.response_id, false)}>
                    No
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>

      {failure && (
        <p role="alert" className="text-xs text-red-300">
          {failure}
        </p>
      )}

      <label className="block">
        <span className="sr-only">Your question for the AI tutor (optional)</span>
        <input
          type="text"
          value={question}
          maxLength={QUESTION_MAX}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question (optional)"
          className="w-full px-3 py-1.5 text-sm rounded-lg bg-slate-900 border border-slate-600 text-gray-200 placeholder:text-gray-500"
        />
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={btn} disabled={busy} onClick={() => ask("hint")}>
          {busy ? "Thinking…" : "Ask for a hint"}
        </button>
        <button type="button" className={btn} disabled={busy || errors.length === 0} onClick={() => ask("explain")}>
          Explain my error
        </button>
        {replies.length > 0 && (
          <button type="button" className={btn} disabled={busy} onClick={() => ask("hint", true)}>
            More help
          </button>
        )}
      </div>
    </section>
  );
}
