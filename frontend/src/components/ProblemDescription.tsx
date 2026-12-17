"use client";

import type { ReactNode } from "react";
import type { Problem } from "../lib/types";

const skillName = (id: string) => id.replaceAll("_", " ");

/** Text with `backtick` spans shown as inline code. */
export function withInlineCode(text: string): ReactNode[] {
  return text.split(/(`[^`]+`)/g).map((part, i) =>
    part.startsWith("`") && part.endsWith("`") && part.length > 2 ? (
      <code key={i} className="rounded-tag bg-code-bg px-1 font-mono text-[0.92em] text-code-text">
        {part.slice(1, -1)}
      </code>
    ) : (
      part
    ),
  );
}

function Difficulty({ level }: { level: number }) {
  return (
    <span className="flex items-center gap-2 text-small text-dust">
      <span aria-hidden="true" className="flex gap-1">
        {Array.from({ length: 5 }, (_, i) => (
          <span
            key={i}
            className={`h-2.5 w-2.5 rounded-full border ${i < level ? "border-butter bg-butter" : "border-dust"}`}
          />
        ))}
      </span>
      Difficulty {level} of 5
    </span>
  );
}

export default function ProblemDescription({ problem, aside }: { problem: Problem | null; aside?: ReactNode }) {
  if (!problem) {
    return <div className="py-6 text-dust">Loading problem…</div>;
  }
  const extra = problem.concepts.filter((c) => c !== problem.category);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <h2 className="font-head text-display font-bold text-chalk">{problem.title}</h2>
        {aside}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Difficulty level={problem.difficulty} />
        <span className="tag">{skillName(problem.category)}</span>
        {extra.map((c) => (
          <span key={c} className="tag font-normal">
            {skillName(c)}
          </span>
        ))}
      </div>

      <p className="max-w-[68ch] text-body text-chalk">{withInlineCode(problem.description)}</p>

      {problem.test_cases.length > 0 && (
        <div>
          <h3 className="mb-2 text-small font-semibold text-chalk">Examples</h3>
          <div className="grid gap-2 sm:grid-cols-2">
            {problem.test_cases.slice(0, 2).map((tc, i) => (
              <div key={i} className="overflow-x-auto rounded-control bg-code-bg px-3 py-2 font-mono text-small text-code-text">
                Input: {JSON.stringify(tc.input)} → Expected: {JSON.stringify(tc.expected)}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
