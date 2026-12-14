"use client";

import { useEffect, useState } from "react";
import { errorMessage, getJSON } from "../../lib/api";
import AnchorPanel from "./AnchorPanel";
import {
  VERDICT_TEXT,
  pct,
  withCi,
  type ArmResult,
  type Balance,
  type ExperimentResults,
} from "../../lib/dashboard";

function OutcomeTable({ variants }: { variants: Record<string, ArmResult> }) {
  const arms = Object.entries(variants);
  const study = arms.some(([, v]) => v.study);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm text-left">
        <caption className="sr-only">Outcomes per arm</caption>
        <thead className="text-gray-400 border-b border-slate-700">
          <tr>
            <th className="py-2 pr-4">Arm</th>
            <th className="py-2 pr-4">Participants</th>
            {study ? (
              <>
                <th className="py-2 pr-4">Pre-test</th>
                <th className="py-2 pr-4">Post-test</th>
                <th className="py-2 pr-4" title="Mean normalized change (Marx & Cummings, 2007), with 95% CI">
                  Learning gain [95% CI]
                </th>
                <th className="py-2 pr-4" title="Raw NASA-TLX workload, 0-100 (lower is less demanding)">TLX</th>
                <th className="py-2 pr-4">SUS</th>
                <th className="py-2 pr-4">Retention</th>
              </>
            ) : (
              <>
                <th className="py-2 pr-4">Sessions</th>
                <th className="py-2 pr-4">Submissions</th>
              </>
            )}
          </tr>
        </thead>
        <tbody className="text-gray-200">
          {arms.map(([name, v]) => (
            <tr key={name} className="border-b border-slate-800">
              <th scope="row" className="py-2 pr-4 font-mono font-medium">{name}</th>
              <td className="py-2 pr-4">{v.participants}</td>
              {study ? (
                <>
                  <td className="py-2 pr-4">{pct(v.study?.pretest_mean)} <span className="text-gray-500">n={v.study?.pretest_n ?? 0}</span></td>
                  <td className="py-2 pr-4">{pct(v.study?.posttest_mean)} <span className="text-gray-500">n={v.study?.posttest_n ?? 0}</span></td>
                  <td className="py-2 pr-4 font-semibold">
                    {withCi(v.study?.normalized_gain_mean ?? null, v.study?.normalized_gain_ci95 ?? null)}{" "}
                    <span className="text-gray-500 font-normal">n={v.study?.normalized_gain_n ?? 0}</span>
                  </td>
                  <td className="py-2 pr-4">{v.study?.tlx_mean?.toFixed(1) ?? "–"}</td>
                  <td className="py-2 pr-4">{v.study?.sus_mean?.toFixed(1) ?? "–"}</td>
                  <td className="py-2 pr-4">{pct(v.study?.retention_mean)}</td>
                </>
              ) : (
                <>
                  <td className="py-2 pr-4">{v.sessions}</td>
                  <td className="py-2 pr-4">{v.total_submissions}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {!study && (
        <p className="mt-2 text-xs text-gray-500">
          This experiment doesn&apos;t run the study flow, so there are no learning-gain measures.
        </p>
      )}
    </div>
  );
}

/** Mean normalized gain per arm with its 95% CI, on the full -1..1 scale (a forest plot). */
function GainChart({ variants }: { variants: Record<string, ArmResult> }) {
  const rows = Object.entries(variants)
    .filter(([, v]) => v.study?.normalized_gain_mean != null)
    .map(([arm, v]) => ({ arm, mean: v.study!.normalized_gain_mean!, ci: v.study!.normalized_gain_ci95 }));
  if (rows.length === 0) return null;

  const left = 90, right = 390, top = 10, rowH = 30;
  const x = (g: number) => left + ((Math.max(-1, Math.min(1, g)) + 1) / 2) * (right - left);
  const height = top + rows.length * rowH + 24;
  const ticks = [-1, -0.5, 0, 0.5, 1];

  return (
    <figure>
      <svg
        viewBox={`0 0 400 ${height}`}
        className="w-full max-w-xl"
        role="img"
        aria-label={`Learning gain per arm: ${rows.map((r) => `${r.arm} ${withCi(r.mean, r.ci)}`).join("; ")}`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={top} y2={height - 20} stroke={t === 0 ? "#64748b" : "#334155"}
              strokeDasharray={t === 0 ? undefined : "3 3"} />
            <text x={x(t)} y={height - 6} textAnchor="middle" fontSize="10" fill="#94a3b8">{t}</text>
          </g>
        ))}
        {rows.map((r, i) => {
          const y = top + i * rowH + rowH / 2;
          return (
            <g key={r.arm}>
              <text x={left - 10} y={y + 4} textAnchor="end" fontSize="12" fill="#e2e8f0" fontFamily="monospace">
                {r.arm}
              </text>
              {r.ci && (
                <line x1={x(r.ci[0])} x2={x(r.ci[1])} y1={y} y2={y} stroke="#a5b4fc" strokeWidth="2" />
              )}
              {r.ci && [r.ci[0], r.ci[1]].map((c, k) => (
                <line key={k} x1={x(c)} x2={x(c)} y1={y - 5} y2={y + 5} stroke="#a5b4fc" strokeWidth="2" />
              ))}
              <circle cx={x(r.mean)} cy={y} r="5" fill="#6366f1" stroke="#e2e8f0" strokeWidth="1.5" />
            </g>
          );
        })}
      </svg>
      <figcaption className="text-xs text-gray-500">
        Mean normalized gain per arm (dot) with its 95% confidence interval (line). Above 0: learners improved.
      </figcaption>
    </figure>
  );
}

function BalancePanel({ balance }: { balance: Balance }) {
  const arms = Object.keys(balance.participants);
  const total = arms.reduce((n, a) => n + balance.participants[a], 0);
  return (
    <div className="space-y-4">
      <div
        role="status"
        className={`rounded-lg px-3 py-2 text-sm ${
          balance.srm_suspected ? "bg-red-950/60 text-red-200 border border-red-800" : "bg-slate-900/60 text-gray-300"
        }`}
      >
        <strong>Sample ratio:</strong>{" "}
        {balance.srm_p_value == null
          ? "no participants yet."
          : balance.srm_suspected
            ? `mismatch (p = ${balance.srm_p_value}). Arm sizes don't match the configured weights: check assignment before trusting results.`
            : `OK (p = ${balance.srm_p_value}).`}{" "}
        {arms.map((a) => (
          <span key={a} className="ml-2 font-mono text-xs">
            {a}: {balance.participants[a]} ({pct(total ? balance.participants[a] / total : null)} vs{" "}
            {pct(balance.expected_share[a])})
          </span>
        ))}
      </div>

      <div
        role="status"
        className={`rounded-lg px-3 py-2 text-sm ${
          balance.pretest_verdict === "not_equivalent"
            ? "bg-red-950/60 text-red-200 border border-red-800"
            : balance.pretest_verdict === "adjust_for_pretest"
              ? "bg-amber-950/60 text-amber-200 border border-amber-800"
              : "bg-slate-900/60 text-gray-300"
        }`}
      >
        <strong>Pre-test equivalence:</strong> {VERDICT_TEXT[balance.pretest_verdict]}
        {balance.pretest_max_smd && (
          <span className="ml-2 font-mono text-xs">
            largest |g| = {Math.abs(balance.pretest_max_smd.g).toFixed(2)} ({balance.pretest_max_smd.arms.join(" vs ")})
          </span>
        )}
      </div>

      {Object.keys(balance.strata).length > 0 && (
        <table className="text-sm text-left">
          <caption className="text-left text-gray-400 text-xs mb-1">Participants per arm within each stratum</caption>
          <thead className="text-gray-400">
            <tr>
              <th className="pr-4 py-1">Stratum</th>
              {arms.map((a) => (
                <th key={a} className="pr-4 py-1 font-mono">{a}</th>
              ))}
            </tr>
          </thead>
          <tbody className="text-gray-200">
            {Object.entries(balance.strata).map(([stratum, counts]) => (
              <tr key={stratum}>
                <th scope="row" className="pr-4 py-1 font-mono font-normal text-gray-300">{stratum}</th>
                {arms.map((a) => (
                  <td key={a} className="pr-4 py-1">{counts[a] ?? 0}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/** Outcomes and balance checks for one experiment. */
export default function ExperimentPanel({ experimentId, anchor = false }: { experimentId: string; anchor?: boolean }) {
  const [results, setResults] = useState<ExperimentResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // The parent remounts this per experiment (key), so state starts empty.
    let cancelled = false;
    getJSON(`/experiments/${experimentId}/results`)
      .then((r: ExperimentResults) => !cancelled && setResults(r))
      .catch((e) => !cancelled && setError(errorMessage(e)));
    return () => {
      cancelled = true;
    };
  }, [experimentId]);

  if (error) return <p className="text-red-400">Could not load results: {error}</p>;
  if (!results) return <p className="text-gray-400">Loading...</p>;
  if (Object.keys(results.variants).length === 0 && !results.balance) {
    return <p className="text-gray-500">No participants yet.</p>;
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
      <div className="space-y-4">
        <h3 className="text-sm font-semibold text-gray-400 uppercase">Outcomes</h3>
        {Object.keys(results.variants).length > 0 ? (
          <OutcomeTable variants={results.variants} />
        ) : (
          <p className="text-gray-500">No participants yet.</p>
        )}
        <GainChart variants={results.variants} />
      </div>
      {results.balance && (
        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-gray-400 uppercase">Balance checks</h3>
          <BalancePanel balance={results.balance} />
        </div>
      )}
      {anchor && (
        <div className="space-y-4 xl:col-span-2">
          <h3 className="text-sm font-semibold text-gray-400 uppercase">Objective anchor: easy vs hard problems</h3>
          <AnchorPanel experimentId={experimentId} />
        </div>
      )}
    </div>
  );
}
