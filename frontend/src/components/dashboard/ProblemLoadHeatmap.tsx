"use client";

import { useEffect, useState } from "react";
import { errorMessage, getJSON } from "../../lib/api";
import { DownloadIcon } from "../ui";
import { HEAT_INK, downloadCsv, heatColor, loadTableRows, loadWord, pct, type ProblemLoad } from "../../lib/dashboard";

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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-prose text-small text-dust">
          <strong className="font-semibold text-chalk">What this shows:</strong> how hard each problem was for learners
          {experimentId ? ", by arm" : ""}. A dash means nobody in that {experimentId ? "arm" : "group"} worked on it.
        </p>
        <button
          type="button"
          className={data && data.problems.length ? "btn btn-secondary" : "btn btn-off"}
          disabled={!data || data.problems.length === 0}
          onClick={() => data && downloadCsv(`load_per_problem${experimentId ? `_${experimentId.slice(0, 8)}` : ""}.csv`, loadTableRows(data))}
        >
          <DownloadIcon /> Export load table
        </button>
      </div>
      {error ? (
        <p className="text-error">Could not load the heatmap: {error}</p>
      ) : !data ? (
        <p className="text-dust">Computing load per problem...</p>
      ) : data.problems.length === 0 ? (
        <p className="text-dust">No problem activity recorded yet.</p>
      ) : (
        <>
          <fieldset className="flex flex-wrap items-center gap-5 text-ui">
            <legend className="sr-only">Heatmap measure</legend>
            {(
              [
                ["mean_load", "Mean load"],
                ["high_share", "Time at high load"],
              ] as [Metric, string][]
            ).map(([value, label]) => (
              <label key={value} className="flex min-h-[44px] cursor-pointer items-center gap-2">
                <input
                  type="radio"
                  name="heatmap-metric"
                  checked={metric === value}
                  onChange={() => setMetric(value)}
                  className="h-4 w-4"
                />
                {label}
              </label>
            ))}
          </fieldset>

          <div className="overflow-x-auto">
            <table className="border-separate border-spacing-1 text-small">
              <caption className="sr-only">Cognitive load per problem and arm</caption>
              <thead>
                <tr className="text-dust">
                  <th scope="col" className="pr-3 text-left font-medium">Problem</th>
                  {data.columns.map((c) => (
                    <th key={c} scope="col" className="px-2 font-mono font-medium">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.problems.map((p) => (
                  <tr key={p.problem_id}>
                    <th scope="row" className="pr-3 text-left font-normal text-chalk">
                      {p.title}
                      {p.difficulty != null && <span className="block text-caption text-dust">Level {p.difficulty}</span>}
                    </th>
                    {data.columns.map((c) => {
                      const cell = p.cells[c];
                      if (!cell) {
                        return (
                          <td key={c} className="w-28 rounded-tag border border-dashed border-edge text-center text-dust">
                            <span aria-hidden>–</span>
                            <span className="sr-only">no data</span>
                          </td>
                        );
                      }
                      const v = cell[metric];
                      return (
                        <td
                          key={c}
                          className="w-28 rounded-tag px-2 py-1.5 text-center font-semibold"
                          style={{ backgroundColor: heatColor(v), color: HEAT_INK }}
                          title={`${p.title} (${c}): mean load ${cell.mean_load.toFixed(2)}, ${pct(cell.high_share)} of time at high load; ${cell.samples} samples from ${cell.learners} learner(s)`}
                        >
                          {metric === "mean_load" ? `${v.toFixed(2)} ${loadWord(v)}` : pct(v)}
                          <span className="block text-caption font-normal">n={cell.learners}</span>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center gap-2 text-caption text-dust" aria-hidden>
            <span>Low</span>
            <span className="h-2 w-40 rounded-tag" style={{ background: `linear-gradient(to right, ${heatColor(0)}, ${heatColor(0.5)}, ${heatColor(1)})` }} />
            <span>High</span>
          </div>
          <p className="text-caption text-dust">
            {data.sessions} sessions, sampled every {data.step_s} s while active. Cells show the value and learner count.
          </p>
        </>
      )}
    </div>
  );
}
