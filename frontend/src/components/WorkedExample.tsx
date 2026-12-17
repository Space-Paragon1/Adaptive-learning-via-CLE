"use client";

import { useState } from "react";
import { stepOfLine, visibleLineCount } from "../lib/itemTypes";
import type { ItemView } from "../lib/types";

const SUBGOAL = /^(\s*)\/\/\s*SUBGOAL:\s*(.*)$/;

/**
 * A worked example (the whole annotated solution) or, with ``stepwise``, a
 * subgoal walkthrough that reveals one labelled step at a time.
 */
export default function WorkedExample({
  view,
  stepwise,
  onTryIt,
}: {
  view: ItemView;
  stepwise: boolean;
  onTryIt: () => void;
}) {
  const lines = (view.code ?? "").replace(/\n$/, "").split("\n");
  const steps = view.steps ?? [];
  const [shown, setShown] = useState(stepwise ? 1 : steps.length);
  const visible = visibleLineCount(steps, shown, lines.length);
  const current = stepwise ? Math.min(shown, steps.length) - 1 : -1;
  const done = shown >= steps.length;

  return (
    <div data-testid="worked-example">
      <p className="mb-3 text-small text-chalk">
        {stepwise
          ? `Step ${Math.max(shown, 1)} of ${steps.length}: read the step, then reveal the next.`
          : "Study this solution. Each comment names the step the code below it does."}
      </p>
      <pre className="overflow-x-auto rounded-inset border border-edge bg-code-bg p-4 font-mono text-code text-code-text">
        {lines.slice(0, visible).map((line, i) => {
          const m = SUBGOAL.exec(line);
          const step = stepOfLine(steps, i);
          const dim = stepwise && step !== current && step !== -1;
          return (
            <div key={i} className={dim ? "text-code-comment" : undefined}>
              {m ? (
                <span className={dim ? "font-semibold" : "font-semibold text-code-number"}>
                  {m[1]}
                  {"// "}
                  {stepOfLine(steps, i) + 1}. {m[2]}
                </span>
              ) : (
                <span>{line || " "}</span>
              )}
            </div>
          );
        })}
      </pre>
      <div className="mt-4 flex items-center gap-3">
        {stepwise && !done && (
          <button
            type="button"
            onClick={() => setShown((s) => s + 1)}
            className="btn-secondary"
          >
            Next step
          </button>
        )}
        {done && (
          <button
            type="button"
            onClick={onTryIt}
            className="btn-primary"
          >
            Try it yourself
          </button>
        )}
      </div>
    </div>
  );
}
