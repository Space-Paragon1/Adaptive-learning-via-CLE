"use client";

import { useEffect, useRef, useState } from "react";
import { PAAS_LABELS, PROMPT_TIMEOUT_MS, type ProbeTrigger } from "../lib/experienceSampling";

const QUESTION: Record<ProbeTrigger, string> = {
  timer: "In the last few minutes, how much mental effort did you invest?",
  after_problem: "On the problem you just solved, how much mental effort did you invest?",
  manual: "Right now, how much mental effort are you investing?",
};

/**
 * A non-blocking prompt for a Paas 1-9 rating. It doesn't take focus (the
 * learner may be typing), is announced to screen readers, and closes itself
 * as a skip after PROMPT_TIMEOUT_MS, unless the learner starts using it: focus or
 * the pointer inside it turns the timeout off (WCAG 2.2.1), so it never vanishes
 * while someone is answering.
 */
export default function EffortProbe({
  trigger,
  onAnswer,
}: {
  trigger: ProbeTrigger;
  onAnswer: (rating: number | null) => void;
}) {
  const answered = useRef(false);
  const answer = (rating: number | null) => {
    if (answered.current) return;
    answered.current = true;
    onAnswer(rating);
  };

  const [engaged, setEngaged] = useState(false);
  useEffect(() => {
    if (engaged) return;
    const t = setTimeout(() => answer(null), PROMPT_TIMEOUT_MS);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engaged]);

  return (
    <section
      role="region"
      aria-label="Effort check"
      aria-live="polite"
      data-engaged={engaged || undefined}
      onFocus={() => setEngaged(true)}
      onPointerEnter={() => setEngaged(true)}
      className="fixed bottom-4 right-4 z-40 w-[22rem] max-w-[calc(100vw-2rem)] bg-slate-800 border border-indigo-500/60 rounded-xl shadow-2xl p-4 space-y-3"
    >
      <p className="text-sm text-white font-medium">{QUESTION[trigger]}</p>
      <div className="grid grid-cols-9 gap-1" role="group" aria-label="Mental effort, 1 to 9">
        {PAAS_LABELS.map((label, i) => (
          <button
            key={i}
            type="button"
            onClick={() => answer(i + 1)}
            title={label}
            aria-label={`${i + 1}: ${label}`}
            className="py-2 rounded-md bg-slate-700 hover:bg-indigo-600 text-sm font-semibold text-white"
          >
            {i + 1}
          </button>
        ))}
      </div>
      <div className="flex justify-between text-[11px] text-gray-400" aria-hidden>
        <span>Very, very low</span>
        <span>Very, very high</span>
      </div>
      <div className="flex items-center justify-between gap-2">
        <button type="button" onClick={() => answer(null)} className="text-xs text-gray-400 hover:text-gray-200 underline">
          Skip
        </button>
        {!engaged && (
          <span className="text-[11px] text-gray-400">Closes in a minute unless you start answering.</span>
        )}
      </div>
    </section>
  );
}
