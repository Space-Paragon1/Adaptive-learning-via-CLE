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
      <div className="text-xs text-gray-400 mb-2">
        {stepwise
          ? `Step ${Math.max(shown, 1)} of ${steps.length}: read the step, then reveal the next.`
          : "Study this solution. Each comment names the step the code below it does."}
      </div>
      <pre className="bg-slate-900 rounded-lg p-4 text-sm font-mono overflow-x-auto leading-6">
        {lines.slice(0, visible).map((line, i) => {
          const m = SUBGOAL.exec(line);
          const step = stepOfLine(steps, i);
          const dim = stepwise && step !== current && step !== -1;
          return (
            <div key={i} className={dim ? "opacity-50" : undefined}>
              {m ? (
                <span className="text-amber-300 font-semibold">
                  {m[1]}
                  {"// "}
                  {stepOfLine(steps, i) + 1}. {m[2]}
                </span>
              ) : (
                <span className="text-gray-200">{line || " "}</span>
              )}
            </div>
          );
        })}
      </pre>
      <div className="flex items-center gap-3 mt-4">
        {stepwise && !done && (
          <button
            type="button"
            onClick={() => setShown((s) => s + 1)}
            className="px-4 py-2 bg-slate-600 hover:bg-slate-500 text-white rounded-lg text-sm font-medium transition"
          >
            Next step
          </button>
        )}
        {done && (
          <button
            type="button"
            onClick={onTryIt}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition"
          >
            Try it yourself
          </button>
        )}
      </div>
    </div>
  );
}
