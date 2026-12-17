"use client";

import { useEffect, useState } from "react";
import Navbar from "../../components/Navbar";
import { hasRole, useAuth } from "../../context/AuthContext";
import { errorMessage, getJSON } from "../../lib/api";
import { Banner, PageMessage } from "../../components/ui";
import { flagged, headline, pct, severity, type Hotspot, type HotspotReport } from "../../lib/instructor";

// Same colours and words as the load gauge.
const SEV: Record<ReturnType<typeof severity>, { bar: string; text: string; word: string }> = {
  high: { bar: "bg-load-high", text: "text-load-high", word: "High" },
  medium: { bar: "bg-load-medium", text: "text-load-medium", word: "Medium" },
  low: { bar: "bg-load-low", text: "text-load-low", word: "Low" },
  none: { bar: "bg-load-track", text: "text-dust", word: "No data" },
};

const WINDOWS = [7, 30, 90, 365];

export default function InstructorPage() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <>
        <Navbar />
        <PageMessage>Loading...</PageMessage>
      </>
    );
  }
  if (!hasRole(user, "instructor")) {
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="mx-auto max-w-[1160px] px-6 py-12 outline-none">
          <h1 className="font-head text-display font-bold text-chalk">Instructors only</h1>
          <p className="mt-2 text-dust">
            {user
              ? "Class hotspots need the instructor role. Ask an admin to grant it."
              : "Log in with an instructor account to see class hotspots."}
          </p>
        </main>
      </>
    );
  }
  return <HotspotsContent />;
}

function HotspotsContent() {
  const [days, setDays] = useState(90);
  const [report, setReport] = useState<HotspotReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    let live = true;
    getJSON(`/instructor/hotspots?days=${days}`)
      .then((r: HotspotReport) => {
        if (!live) return;
        setReport(r);
        setError(null);
      })
      .catch((e) => live && setError(errorMessage(e)));
    return () => {
      live = false;
    };
  }, [days]);

  const rows = report ? (showAll ? report.problems : flagged(report)) : [];

  const flaggedCount = report ? flagged(report).length : 0;

  return (
    <>
      <Navbar />
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1160px] px-6 py-10 outline-none">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-head text-display font-bold text-chalk">Class hotspots</h1>
            <p className="mt-2 max-w-2xl text-dust">
              Items that overload many learners, worst first, so you can fix the item itself.
              Only class totals are shown, and only for items at least{" "}
              {report?.min_learners ?? 5} learners worked on.
            </p>
          </div>
          <label className="flex items-center gap-3 text-small text-dust">
            Period
            <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="field w-auto">
              {WINDOWS.map((d) => (
                <option key={d} value={d}>
                  last {d} days
                </option>
              ))}
            </select>
          </label>
        </div>

        {error && (
          <Banner role="alert" tone="error" title="Could not load class hotspots" className="mt-6">
            {error}
          </Banner>
        )}
        {!report && !error && <p className="mt-6 text-dust">Loading...</p>}

        {report && (
          <>
            <dl data-testid="hotspot-summary" className="mt-6 grid grid-cols-2 gap-y-4 border-y border-line py-5 lg:grid-cols-4">
              <Big value={report.sessions} label="sessions" />
              <Big value={report.problems.length} label="items with enough learners" />
              <Big value={report.withheld_items} label={`withheld (fewer than ${report.min_learners} learners)`} />
              <Big value={flaggedCount} label="items with a flag" />
            </dl>
            <p className="mt-6 max-w-prose text-small text-dust">
              <strong className="font-semibold text-chalk">What this shows:</strong> the problems your class struggles
              with most, and what you could change about each one.
            </p>
            <label className="mt-3 inline-flex min-h-[44px] cursor-pointer items-center gap-3 text-ui">
              <input type="checkbox" className="h-5 w-5" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
              Show items with no flags too
            </label>

            {rows.length === 0 ? (
              <div className="panel mt-4 p-6" data-testid="no-hotspots">
                <p className="text-chalk">
                  {report.problems.length === 0
                    ? "Not enough learners yet: an item appears once enough learners have worked on it."
                    : "No hotspots: no item crosses a flag threshold."}
                </p>
              </div>
            ) : (
              <ol className="mt-4 space-y-3">
                {rows.map((h, i) => (
                  <HotspotCard key={h.problem_id} h={h} rank={i + 1} />
                ))}
              </ol>
            )}

            <p className="mt-8 max-w-3xl text-caption text-dust">
              A learner counts as overloaded on an item when at least {pct(report.thresholds.overload_share)} of
              their load samples on it (one every {report.thresholds.step_s} s while active, at least{" "}
              {report.thresholds.min_samples}) read as high. Load is estimated from interaction patterns and may
              be wrong for any one learner; read it across the class.
            </p>
          </>
        )}
      </main>
    </>
  );
}

function Big({ value, label }: { value: number; label: string }) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-small text-dust">{label}</dt>
      <dd className="text-[32px] font-semibold leading-10 text-chalk">{value.toLocaleString()}</dd>
    </div>
  );
}

function HotspotCard({ h, rank }: { h: Hotspot; rank: number }) {
  const sev = SEV[severity(h.overload_rate)];
  return (
    <li className="panel grid grid-cols-1 gap-6 p-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]" data-testid="hotspot">
      <div className="flex gap-4">
        <span className="font-head text-title font-bold text-dust" aria-hidden>
          {rank}
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="font-head text-heading font-bold text-chalk">{headline(h)}</h2>
          <p className="mt-1 text-small text-dust">
            {h.skill ?? "—"} · difficulty {h.difficulty ?? "—"} · {h.learners} learners
          </p>
          <div className="mt-4 flex items-center gap-3">
            <div
              className="h-2.5 flex-1 overflow-hidden rounded-tag bg-load-track"
              role="meter"
              aria-label="Share of learners overloaded"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round((h.overload_rate ?? 0) * 100)}
              aria-valuetext={`${pct(h.overload_rate ?? 0)}, ${sev.word.toLowerCase()}`}
            >
              <div className={`h-full ${sev.bar}`} style={{ width: pct(h.overload_rate ?? 0) }} />
            </div>
            <span className={`text-small font-semibold ${sev.text}`}>{sev.word}</span>
          </div>
        </div>
      </div>
      <div>
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Stat label="Overloaded" value={pct(h.overload_rate)} />
          <Stat label="Solved" value={pct(h.solve_rate)} />
          <Stat label="Median submissions" value={h.median_attempts == null ? "—" : String(h.median_attempts)} />
          <Stat label="Opened a hint" value={pct(h.hint_rate)} />
          <Stat label="Median minutes" value={h.median_minutes == null ? "—" : String(h.median_minutes)} />
        </dl>
        {h.reasons.length > 0 && (
          <ul className="mt-4 list-[circle] space-y-2 border-t border-line pl-5 pt-4 text-small">
            {h.reasons.map((r) => (
              <li key={r.code} className="text-dust">
                <span className="font-semibold text-chalk">{r.text}.</span> {r.suggest}
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-caption text-dust">{label}</dt>
      <dd className="text-heading font-semibold text-chalk">{value}</dd>
    </div>
  );
}
