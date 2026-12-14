"use client";

import { useEffect, useState } from "react";
import { errorMessage } from "../lib/api";
import { finishLearning, formatRemaining, msUntil, type StudyState } from "../lib/study";

/** Shown above the tutor during a study's learning phase. */
export default function StudyBanner({
  state,
  fetchedAt,
  onChange,
}: {
  state: StudyState;
  fetchedAt: number;
  onChange: (s: StudyState) => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  const remaining =
    state.learning_ends_at_ms != null && state.server_now_ms != null
      ? msUntil(state.learning_ends_at_ms, state.server_now_ms, fetchedAt, now)
      : 0;

  return (
    <div
      role="region"
      aria-label="Study progress"
      className="flex items-center gap-4 flex-wrap px-4 py-3 bg-indigo-950/60 border-b border-indigo-800/60 text-sm"
    >
      <span className="text-indigo-200 font-medium">Learning phase</span>
      <span className="text-gray-300">
        {remaining > 0
          ? `Work on the problems for at least ${formatRemaining(remaining)} more.`
          : "You can carry on, or finish when you're ready."}
      </span>
      <button
        type="button"
        disabled={remaining > 0 || saving}
        onClick={async () => {
          if (!window.confirm("Finish the learning phase? You won't be able to come back to the problems.")) return;
          setSaving(true);
          try {
            onChange(await finishLearning());
          } catch (e) {
            setError(errorMessage(e));
            setSaving(false);
          }
        }}
        className="ml-auto px-4 py-1.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg font-medium"
      >
        Finish learning phase
      </button>
      {error && <span className="text-red-400" role="alert">{error}</span>}
    </div>
  );
}
