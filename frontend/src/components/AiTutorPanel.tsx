"use client";

import { useRef, useState } from "react";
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
import { Banner } from "./ui";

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
    if (busy) return;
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

  // The reply whose Yes/No buttons were just pressed; its thanks takes focus once.
  const focusThanks = useRef<number | null>(null);

  function rate(id: number, helpful: boolean) {
    focusThanks.current = id;
    setReplies((rs) => rs.map((r) => (r.response_id === id ? { ...r, rated: true } : r)));
    rateReply(id, helpful).catch(() => {});
  }

  const noErrors = errors.length === 0;

  return (
    <section aria-labelledby="ai-tutor-title" className="side-section space-y-3">
      <div>
        <h2 id="ai-tutor-title" className="heading">
          AI tutor
        </h2>
        <p className="mt-1 text-small text-dust">Guides you; never gives the answer</p>
      </div>

      <div aria-live="polite" className="space-y-2">
        {replies.map((r) => (
          <div key={r.response_id} data-testid="ai-tutor-reply" className="rounded-inset bg-surface px-4 py-3 text-ui text-chalk">
            <span className="mr-1 font-semibold">{LEVEL_LABEL[r.level_name]}:</span>
            {segments(r.message).map((s, i) =>
              s.code ? (
                <code key={i} className="rounded-tag bg-code-bg px-1 font-mono text-[0.92em] text-code-text">
                  {s.text}
                </code>
              ) : (
                <span key={i}>{s.text}</span>
              ),
            )}
            <div className="mt-2 flex items-center gap-1 text-small text-dust">
              {r.rated ? (
                // Takes focus when the Yes/No buttons go away, so focus isn't dropped.
                <span
                  ref={(el) => {
                    if (el && focusThanks.current === r.response_id) {
                      focusThanks.current = null;
                      el.focus();
                    }
                  }}
                  tabIndex={-1}
                  className="outline-none"
                >
                  Thanks for the feedback.
                </span>
              ) : (
                <>
                  <span className="mr-1">Did this help?</span>
                  <button type="button" className="btn-text min-h-[36px]" onClick={() => rate(r.response_id, true)}>
                    Yes
                  </button>
                  <button type="button" className="btn-text min-h-[36px]" onClick={() => rate(r.response_id, false)}>
                    No
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>

      {failure && <Banner role="alert" tone="error" title={failure} />}

      <label className="label">
        Ask a question (optional)
        <input
          type="text"
          value={question}
          maxLength={QUESTION_MAX}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question (optional)"
          className="field mt-2 font-normal"
        />
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-quiet" aria-disabled={busy} onClick={() => ask("hint")}>
          {busy ? "Thinking…" : "Ask for a hint"}
        </button>
        <button
          type="button"
          className={noErrors ? "btn-off" : "btn-quiet"}
          disabled={noErrors}
          aria-disabled={busy}
          onClick={() => ask("explain")}
        >
          Explain my error
        </button>
        {replies.length > 0 && (
          <button type="button" className="btn-quiet" aria-disabled={busy} onClick={() => ask("hint", true)}>
            More help
          </button>
        )}
      </div>
    </section>
  );
}
