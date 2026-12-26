"use client";

import { useEffect, useRef, useState } from "react";
import { PAAS_LABELS, PROMPT_TIMEOUT_MS, type ProbeTrigger } from "../lib/experienceSampling";

export const QUESTION: Record<ProbeTrigger, string> = {
  timer: "In the last few minutes, how much mental effort did you invest?",
  after_problem: "On the problem you just solved, how much mental effort did you invest?",
  manual: "Right now, how much mental effort are you investing?",
};

/**
 * A non-blocking prompt for a Paas 1-9 rating. It doesn't take focus (the
 * learner may be typing). The tutor announces it through a status message that is
 * always on the page (a live region added with its text already in it is often not
 * read). It closes itself
 * as a skip after PROMPT_TIMEOUT_MS, unless the learner starts using it: focus or
 * the pointer inside it turns the timeout off (WCAG 2.2.1), so it never vanishes
 * while someone is answering.
 */
export default function EffortProbe({
  trigger,
  onAnswer,
}: {
  trigger: ProbeTrigger;
  /** hadFocus: focus was inside the prompt, so the tutor puts it somewhere sensible. */
  onAnswer: (rating: number | null, hadFocus: boolean) => void;
}) {
  const answered = useRef(false);
  const box = useRef<HTMLElement>(null);
  const answer = (rating: number | null) => {
    if (answered.current) return;
    answered.current = true;
    onAnswer(rating, box.current?.contains(document.activeElement) ?? false);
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
      ref={box}
      role="region"
      aria-label="Effort check"
      data-engaged={engaged || undefined}
      onFocus={() => setEngaged(true)}
      onPointerEnter={() => setEngaged(true)}
      className="fixed bottom-4 right-4 z-40 w-[27rem] max-w-[calc(100vw-2rem)] space-y-3 rounded-panel border border-butter bg-surface p-5 shadow-float"
    >
      <p className="font-head text-heading font-bold text-chalk">{QUESTION[trigger]}</p>
      <div className="grid grid-cols-9 gap-1.5" role="group" aria-label="Mental effort, 1 to 9">
        {PAAS_LABELS.map((label, i) => (
          <button
            key={i}
            type="button"
            onClick={() => answer(i + 1)}
            title={label}
            aria-label={`${i + 1}: ${label}`}
            className="flex min-h-[44px] items-center justify-center rounded-control border border-edge bg-ledge text-ui font-semibold text-chalk transition-colors duration-150 hover:bg-butter hover:text-butter-ink"
          >
            {i + 1}
          </button>
        ))}
      </div>
      <div className="flex justify-between text-caption text-dust" aria-hidden>
        <span>Very, very low</span>
        <span>Very, very high</span>
      </div>
      <div className="flex items-center justify-between gap-2">
        <button type="button" onClick={() => answer(null)} className="btn-text">
          Skip
        </button>
        {!engaged && (
          <span className="text-caption text-dust">Closes in a minute unless you start answering.</span>
        )}
      </div>
    </section>
  );
}
