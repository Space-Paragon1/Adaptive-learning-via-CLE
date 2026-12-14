"use client";

import { useEffect, useState } from "react";
import { errorMessage, getJSON } from "../../lib/api";
import { heatColor, pct, type ProblemLoad } from "../../lib/dashboard";

type Metric = "mean_load" | "high_share";

/** Load per problem (rows) and arm (columns), from the estimated load while learners worked on it. */
export default function ProblemLoadHeatmap({ experimentId }: { experimentId: string | null }) {
  const [data, setData] = useState<ProblemLoad | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState<Metric>("mean_load");

  useEffect(() => {
    // The parent remounts this per experiment (key), so state starts empty.
    let cancelled = false;
    const q = experimentId ? `?experiment_id=${encodeURIComponent(experimentId)}` : "";
    getJSON(`/analytics/problem_load${q}`)
      .then((d: ProblemLoad) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorMessage(e)));
    return () => {
      cancelled = true;
    };
  }, [experimentId]);

  if (error) return <p className="text-red-400">Could not load the heatmap: {error}</p>;
  if (!data) return <p className="text-gray-400">Computing load per problem...</p>;
  if (data.problems.length === 0) return <p className="text-gray-500">No problem activity recorded yet.</p>;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-4 text-sm text-gray-300 flex-wrap">
        <fieldset className="flex items-center gap-3">
          <legend className="sr-only">Heatmap measure</legend>
          {(
            [
              ["mean_load", "Mean load"],
              ["high_share", "Time at high load"],
            ] as [Metric, string][]
          ).map(([value, label]) => (
            <label key={value} className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="radio"
                name="heatmap-metric"
                checked={metric === value}
                onChange={() => setMetric(value)}
                className="accent-blue-500"
              />
              {label}
            </label>
          ))}
        </fieldset>
        <span className="text-gray-500 text-xs">
          {data.sessions} sessions, sampled every {data.step_s} s while active. Cells show the value and learner count.
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="text-sm border-separate border-spacing-1">
          <caption className="sr-only">Cognitive load per problem and arm</caption>
          <thead>
            <tr className="text-gray-400">
              <th className="text-left pr-3 font-medium">Problem</th>
              {data.columns.map((c) => (
                <th key={c} className="px-2 font-mono font-medium">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.problems.map((p) => (
              <tr key={p.problem_id}>
                <th scope="row" className="text-left pr-3 font-normal text-gray-200 whitespace-nowrap">
                  {p.title}
                  {p.difficulty != null && <span className="ml-1 text-xs text-gray-500">d{p.difficulty}</span>}
                </th>
                {data.columns.map((c) => {
                  const cell = p.cells[c];
                  if (!cell) {
                    return <td key={c} className="w-24 text-center text-gray-600 bg-slate-900/50 rounded">–</td>;
                  }
                  const v = cell[metric];
                  return (
                    <td
                      key={c}
                      className="w-24 text-center text-white rounded px-2 py-1"
                      style={{ backgroundColor: heatColor(v) }}
                      title={`${p.title} (${c}): mean load ${cell.mean_load.toFixed(2)}, ${pct(cell.high_share)} of time at high load; ${cell.samples} samples from ${cell.learners} learner(s)`}
                    >
                      {metric === "mean_load" ? v.toFixed(2) : pct(v)}
                      <span className="block text-[10px] opacity-75">n={cell.learners}</span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-2 text-xs text-gray-400" aria-hidden>
        <span>Low</span>
        <span className="h-2 w-32 rounded" style={{ background: `linear-gradient(to right, ${heatColor(0)}, ${heatColor(0.5)}, ${heatColor(1)})` }} />
        <span>High</span>
      </div>
    </div>
  );
}
