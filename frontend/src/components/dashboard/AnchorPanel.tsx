"use client";

import { useEffect, useState } from "react";
import { errorMessage, getJSON } from "../../lib/api";
import { pct, type AnchorValidity, type PairedResult } from "../../lib/dashboard";

function Row({ label, r }: { label: string; r: PairedResult }) {
  const f = (x: number | null | undefined, d = 2) => (x == null ? "–" : x.toFixed(d));
  return (
    <tr className="border-b border-slate-800">
      <th scope="row" className="py-2 pr-4 text-left font-normal text-gray-300">{label}</th>
      <td className="py-2 pr-4">{r.n}</td>
      <td className="py-2 pr-4">{f(r.mean_diff)}</td>
      <td className="py-2 pr-4">{f(r.dz)}</td>
      <td className="py-2 pr-4">{r.p_value == null ? "–" : r.p_value}</td>
      <td className="py-2 pr-4">{pct(r.share_hard_higher)}</td>
      <td className="py-2 pr-4">{f(r.auc ?? null)}</td>
    </tr>
  );
}

/** Objective anchor: does estimated load (and self-report) rise on known-hard problems? */
export default function AnchorPanel({ experimentId }: { experimentId: string }) {
  const [data, setData] = useState<AnchorValidity | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // The parent remounts this per experiment (key), so state starts empty.
    let cancelled = false;
    getJSON(`/analytics/anchor?experiment_id=${encodeURIComponent(experimentId)}`)
      .then((d: AnchorValidity) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorMessage(e)));
    return () => {
      cancelled = true;
    };
  }, [experimentId]);

  if (error) return <p className="text-red-400">Could not load the anchor analysis: {error}</p>;
  if (!data) return <p className="text-gray-400">Loading...</p>;
  if (data.participants === 0) return <p className="text-gray-500">No anchor trials yet.</p>;

  return (
    <div className="space-y-2">
      <table className="text-sm text-gray-200">
        <caption className="text-left text-xs text-gray-400 mb-1">
          Hard minus easy, within each person ({data.participants} participants, {data.trials.easy} easy and{" "}
          {data.trials.hard} hard trials, {data.timeouts} timed out)
        </caption>
        <thead className="text-gray-400 border-b border-slate-700">
          <tr>
            <th className="py-2 pr-4 text-left">Measure</th>
            <th className="py-2 pr-4 text-left">n</th>
            <th className="py-2 pr-4 text-left">Mean diff</th>
            <th className="py-2 pr-4 text-left" title="Paired effect size: mean difference / SD of differences">dz</th>
            <th className="py-2 pr-4 text-left">p</th>
            <th className="py-2 pr-4 text-left">Hard &gt; easy</th>
            <th className="py-2 pr-4 text-left" title="Chance a hard trial's mean load beats an easy one's">AUC</th>
          </tr>
        </thead>
        <tbody>
          <Row label="Estimated load" r={data.load} />
          <Row label="Self-reported effort (Paas)" r={data.self_report} />
        </tbody>
      </table>
      <p className="text-xs text-gray-500">
        A valid load estimate should be clearly higher on the hard trials (positive difference, AUC well above 0.5),
        independently of what learners report.
      </p>
    </div>
  );
}
