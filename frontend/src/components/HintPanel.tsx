"use client";

import { useState } from "react";

interface Hint {
  id: string;
  text: string;
  level: number;
}

/** ``revealTo``: hints opened for the learner by the tutor (at least this many are shown). */
export default function HintPanel({
  hints,
  onHintOpen,
  revealTo = 0,
}: {
  hints: Hint[];
  onHintOpen: (hintId: string) => void;
  revealTo?: number;
}) {
  const [opened, setOpened] = useState(0);
  const revealedLevel = Math.max(opened, revealTo);

  const sorted = [...hints].sort((a, b) => a.level - b.level);

  function revealNext() {
    const nextLevel = revealedLevel + 1;
    setOpened(nextLevel);
    const hint = sorted.find((h) => h.level === nextLevel);
    if (hint) onHintOpen(hint.id);
  }

  const visibleHints = sorted.filter((h) => h.level <= revealedLevel);
  const hasMore = revealedLevel < sorted.length;

  return (
    <section aria-labelledby="hints-title" className="side-section space-y-3">
      <h2 id="hints-title" className="heading">
        Hints
      </h2>

      {/* One live region for both states, so a newly revealed hint is read out. */}
      <div aria-live="polite">
        {visibleHints.length === 0 ? (
          <p className="text-small text-dust">No hints revealed yet. Use Reveal hint to get help.</p>
        ) : (
          <div className="space-y-2">
            {visibleHints.map((h) => (
              <div key={h.id} className="rounded-inset bg-surface px-4 py-3 text-ui text-chalk">
                <span className="mr-1 font-semibold">Level {h.level}:</span>
                {h.text}
              </div>
            ))}
          </div>
        )}
      </div>

      {hasMore && (
        <button type="button" onClick={revealNext} className="btn-quiet">
          Reveal hint ({revealedLevel}/{sorted.length})
        </button>
      )}
    </section>
  );
}
