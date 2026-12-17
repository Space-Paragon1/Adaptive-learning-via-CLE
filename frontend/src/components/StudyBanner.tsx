"use client";

import { useEffect, useState } from "react";
import { errorMessage } from "../lib/api";
import { Banner, ClockIcon } from "./ui";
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
      className="flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-line bg-surface px-4 py-3 md:px-6"
    >
      <span className="flex items-center gap-2 text-ui font-semibold text-chalk">
        <ClockIcon className="text-butter" />
        Learning phase
      </span>
      <span className="text-ui text-chalk">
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
        className={`ml-auto ${remaining > 0 ? "btn-off" : "btn-primary"}`}
      >
        Finish learning phase
      </button>
      {error && <Banner role="alert" tone="error" title={error} className="w-full" />}
    </div>
  );
}
