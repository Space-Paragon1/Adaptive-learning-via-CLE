"use client";

import { useEffect, useState } from "react";
import { errorMessage, getJSON } from "../../lib/api";
import { pct, type AnchorValidity, type PairedResult } from "../../lib/dashboard";

function Row({ label, r }: { label: string; r: PairedResult }) {
  const f = (x: number | null | undefined, d = 2) => (x == null ? "–" : x.toFixed(d));
  return (
    <tr className="border-b border-line">
      <th scope="row" className="py-2 pr-4 text-left font-normal text-chalk">{label}</th>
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

  if (error) return <p className="text-error">Could not load the anchor analysis: {error}</p>;
  if (!data) return <p className="text-dust">Loading...</p>;
  if (data.participants === 0) return <p className="text-dust">No anchor trials yet.</p>;

  return (
    <div className="space-y-2">
      <table className="text-small text-chalk">
        <caption className="mb-1 text-left text-caption text-dust">
          Hard minus easy, within each person ({data.participants} participants, {data.trials.easy} easy and{" "}
          {data.trials.hard} hard trials, {data.timeouts} timed out)
        </caption>
        <thead className="border-b border-edge text-dust">
          <tr>
            <th scope="col" className="py-2 pr-4 text-left font-medium">Measure</th>
            <th scope="col" className="py-2 pr-4 text-left font-medium">n</th>
            <th scope="col" className="py-2 pr-4 text-left font-medium">Mean diff</th>
            <th scope="col" className="py-2 pr-4 text-left font-medium" title="Paired effect size: mean difference / SD of differences">dz</th>
            <th scope="col" className="py-2 pr-4 text-left font-medium">p</th>
            <th scope="col" className="py-2 pr-4 text-left font-medium">Hard &gt; easy</th>
            <th scope="col" className="py-2 pr-4 text-left font-medium" title="Chance a hard trial's mean load beats an easy one's">AUC</th>
          </tr>
        </thead>
        <tbody>
          <Row label="Estimated load" r={data.load} />
          <Row label="Self-reported effort (Paas)" r={data.self_report} />
        </tbody>
      </table>
      <p className="text-caption text-dust">
        A valid load estimate should be clearly higher on the hard trials (positive difference, AUC well above 0.5),
        independently of what learners report.
      </p>
    </div>
  );
}
