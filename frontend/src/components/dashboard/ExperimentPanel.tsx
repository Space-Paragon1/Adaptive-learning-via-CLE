"use client";

import { useEffect, useState, type ReactNode } from "react";
import { errorMessage, getJSON } from "../../lib/api";
import AnchorPanel from "./AnchorPanel";
import { CheckIcon, DownloadIcon, WarningIcon } from "../ui";
import {
  VERDICT_TEXT,
  downloadCsv,
  outcomesRows,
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
      <table className="w-full text-left text-small">
        <caption className="sr-only">Outcomes per arm</caption>
        <thead className="border-b border-edge text-dust">
          <tr>
            <th scope="col" className="py-2 pr-4 font-medium">Arm</th>
            <th scope="col" className="py-2 pr-4 font-medium">Participants</th>
            {study ? (
              <>
                <th scope="col" className="py-2 pr-4 font-medium">Pre-test</th>
                <th scope="col" className="py-2 pr-4 font-medium">Post-test</th>
                <th scope="col" className="py-2 pr-4 font-medium" title="Mean normalized change (Marx & Cummings, 2007), with 95% CI">
                  Learning gain [95% CI]
                </th>
                <th scope="col" className="py-2 pr-4 font-medium" title="Raw NASA-TLX workload, 0-100 (lower is less demanding)">TLX</th>
                <th scope="col" className="py-2 pr-4 font-medium">SUS</th>
                <th scope="col" className="py-2 pr-4 font-medium">Retention</th>
              </>
            ) : (
              <>
                <th scope="col" className="py-2 pr-4 font-medium">Sessions</th>
                <th scope="col" className="py-2 pr-4 font-medium">Submissions</th>
              </>
            )}
          </tr>
        </thead>
        <tbody className="text-chalk">
          {arms.map(([name, v]) => (
            <tr key={name} className="border-b border-line">
              <th scope="row" className="py-3 pr-4 font-mono font-semibold">{name}</th>
              <td className="py-2 pr-4">{v.participants}</td>
              {study ? (
                <>
                  <td className="py-2 pr-4">{pct(v.study?.pretest_mean)} <span className="text-dust">n={v.study?.pretest_n ?? 0}</span></td>
                  <td className="py-2 pr-4">{pct(v.study?.posttest_mean)} <span className="text-dust">n={v.study?.posttest_n ?? 0}</span></td>
                  <td className="py-2 pr-4 font-semibold">
                    {withCi(v.study?.normalized_gain_mean ?? null, v.study?.normalized_gain_ci95 ?? null)}{" "}
                    <span className="font-normal text-dust">n={v.study?.normalized_gain_n ?? 0}</span>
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
        <p className="mt-2 text-caption text-dust">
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
        className="w-full max-w-lg"
        role="img"
        aria-label={`Learning gain per arm: ${rows.map((r) => `${r.arm} ${withCi(r.mean, r.ci)}`).join("; ")}`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={top} y2={height - 20} stroke={t === 0 ? "#7C9788" : "#345045"}
              strokeDasharray={t === 0 ? undefined : "3 3"} />
            <text x={x(t)} y={height - 6} textAnchor="middle" fontSize="11" fill="#B3C2B7">{t}</text>
          </g>
        ))}
        {rows.map((r, i) => {
          const y = top + i * rowH + rowH / 2;
          return (
            <g key={r.arm}>
              <text x={left - 10} y={y + 4} textAnchor="end" fontSize="13" fill="#F3F1E7" fontFamily="var(--font-mono), monospace">
                {r.arm}
              </text>
              {r.ci && (
                <line x1={x(r.ci[0])} x2={x(r.ci[1])} y1={y} y2={y} stroke="#F3D67C" strokeWidth="2" />
              )}
              {r.ci && [r.ci[0], r.ci[1]].map((c, k) => (
                <line key={k} x1={x(c)} x2={x(c)} y1={y - 5} y2={y + 5} stroke="#F3D67C" strokeWidth="2" />
              ))}
              <circle cx={x(r.mean)} cy={y} r="5" fill="#F3D67C" stroke="#14221D" strokeWidth="1.5" />
            </g>
          );
        })}
      </svg>
      <figcaption className="text-caption text-dust">
        Mean normalized gain per arm (dot) with its 95% confidence interval (line). Above 0: learners improved.
      </figcaption>
    </figure>
  );
}

function Check({ tone, title, children, detail }: { tone: "ok" | "warn" | "bad"; title: string; children: ReactNode; detail?: ReactNode }) {
  const box = tone === "bad" ? "border border-error bg-error-bg" : tone === "warn" ? "border border-wrong bg-wrong-bg" : "bg-board";
  const Icon = tone === "ok" ? CheckIcon : WarningIcon;
  const iconColor = tone === "bad" ? "text-error" : tone === "warn" ? "text-wrong" : "text-correct";
  return (
    <div role="status" className={`flex gap-3 rounded-inset px-4 py-3 text-small ${box}`}>
      <Icon className={`mt-0.5 ${iconColor}`} />
      <div>
        <p className="text-chalk">
          <strong className="font-semibold">{title}:</strong> {children}
        </p>
        {detail && <p className="mt-1 font-mono text-caption text-dust">{detail}</p>}
      </div>
    </div>
  );
}

function BalancePanel({ balance }: { balance: Balance }) {
  const arms = Object.keys(balance.participants);
  const total = arms.reduce((n, a) => n + balance.participants[a], 0);
  const verdict = balance.pretest_verdict;
  return (
    <div className="space-y-3">
      <Check
        tone={balance.srm_suspected ? "bad" : "ok"}
        title="Sample ratio"
        detail={arms.map((a) => (
          <span key={a} className="mr-3 inline-block">
            {a}: {balance.participants[a]} ({pct(total ? balance.participants[a] / total : null)} vs{" "}
            {pct(balance.expected_share[a])})
          </span>
        ))}
      >
        {balance.srm_p_value == null
          ? "no participants yet."
          : balance.srm_suspected
            ? `mismatch (p = ${balance.srm_p_value}). Arm sizes don't match the configured weights: check assignment before trusting results.`
            : `OK (p = ${balance.srm_p_value}).`}
      </Check>

      <Check
        tone={verdict === "not_equivalent" ? "bad" : verdict === "adjust_for_pretest" ? "warn" : "ok"}
        title="Pre-test equivalence"
        detail={
          balance.pretest_max_smd &&
          `largest |g| = ${Math.abs(balance.pretest_max_smd.g).toFixed(2)} (${balance.pretest_max_smd.arms.join(" vs ")})`
        }
      >
        {VERDICT_TEXT[verdict]}
      </Check>

      {Object.keys(balance.strata).length > 0 && (
        <table className="text-left text-small">
          <caption className="mb-1 whitespace-nowrap text-left text-caption text-dust">Participants per arm within each stratum</caption>
          <thead className="text-dust">
            <tr>
              <th scope="col" className="py-1 pr-4 font-medium">Stratum</th>
              {arms.map((a) => (
                <th key={a} scope="col" className="py-1 pr-4 font-mono font-medium">{a}</th>
              ))}
            </tr>
          </thead>
          <tbody className="text-chalk">
            {Object.entries(balance.strata).map(([stratum, counts]) => (
              <tr key={stratum}>
                <th scope="row" className="py-1 pr-4 font-mono font-normal">{stratum}</th>
                {arms.map((a) => (
                  <td key={a} className="py-1 pr-4">{counts[a] ?? 0}</td>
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

  const hasArms = results ? Object.keys(results.variants).length > 0 : false;
  const study = results ? Object.values(results.variants).some((v) => v.study) : false;

  let body: ReactNode;
  if (error) body = <p className="text-error">Could not load results: {error}</p>;
  else if (!results) body = <p className="text-dust">Loading...</p>;
  else if (!hasArms && !results.balance) body = <p className="text-dust">No participants yet.</p>;
  else
    body = (
      <div className="space-y-6">
        <div className="space-y-3">
          <h3 className="text-ui font-semibold text-chalk">Outcomes</h3>
          {hasArms ? <OutcomeTable variants={results.variants} /> : <p className="text-dust">No participants yet.</p>}
        </div>
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <GainChart variants={results.variants} />
          {results.balance && (
            <div className="space-y-3">
              <h3 className="text-ui font-semibold text-chalk">Balance checks</h3>
              <BalancePanel balance={results.balance} />
            </div>
          )}
        </div>
        {anchor && (
          <div className="space-y-3">
            <h3 className="text-ui font-semibold text-chalk">Objective anchor: easy vs hard problems</h3>
            <AnchorPanel experimentId={experimentId} />
          </div>
        )}
      </div>
    );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-prose text-small text-dust">
          <strong className="font-semibold text-chalk">What this shows:</strong>{" "}
          {study
            ? "whether learners in each study arm improved between the pre-test and the post-test, and how demanding they found the tutor."
            : "how many learners each arm reached and how they did, with checks that the arms are balanced."}
        </p>
        <button
          type="button"
          className={hasArms ? "btn btn-secondary" : "btn btn-off"}
          disabled={!hasArms}
          onClick={() => results && downloadCsv(`outcomes_${experimentId.slice(0, 8)}.csv`, outcomesRows(results.variants))}
        >
          <DownloadIcon /> Export outcomes
        </button>
      </div>
      {body}
    </div>
  );
}
