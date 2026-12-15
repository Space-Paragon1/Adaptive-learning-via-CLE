"use client";

import { useEffect, useState } from "react";
import Navbar from "../../components/Navbar";
import { hasRole, useAuth } from "../../context/AuthContext";
import { errorMessage, getJSON } from "../../lib/api";
import { flagged, headline, pct, severity, type Hotspot, type HotspotReport } from "../../lib/instructor";

const BAR: Record<ReturnType<typeof severity>, string> = {
  high: "bg-red-500",
  medium: "bg-amber-400",
  low: "bg-emerald-500",
  none: "bg-slate-600",
};

const WINDOWS = [7, 30, 90, 365];

export default function InstructorPage() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="outline-none max-w-6xl mx-auto px-4 py-8 text-gray-400">Loading...</main>
      </>
    );
  }
  if (!hasRole(user, "instructor")) {
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="outline-none max-w-6xl mx-auto px-4 py-8">
          <h1 className="text-2xl font-bold text-white">Instructors only</h1>
          <p className="mt-2 text-gray-400">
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

  return (
    <>
      <Navbar />
      <main id="main" tabIndex={-1} className="outline-none max-w-6xl mx-auto px-4 py-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">Class hotspots</h1>
            <p className="mt-1 text-sm text-gray-400 max-w-2xl">
              Items that overload many learners, worst first, so you can fix the item itself.
              Only class totals are shown, and only for items at least{" "}
              {report?.min_learners ?? 5} learners worked on.
            </p>
          </div>
          <label className="text-sm text-gray-300">
            Period{" "}
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="ml-1 rounded bg-slate-800 border border-slate-600 px-2 py-1 text-white"
            >
              {WINDOWS.map((d) => (
                <option key={d} value={d}>
                  last {d} days
                </option>
              ))}
            </select>
          </label>
        </div>

        {error && (
          <p role="alert" className="mt-6 text-red-400">
            {error}
          </p>
        )}
        {!report && !error && <p className="mt-6 text-gray-400">Loading...</p>}

        {report && (
          <>
            <p className="mt-6 text-sm text-gray-400" data-testid="hotspot-summary">
              {report.sessions} sessions · {report.problems.length} items with enough learners
              {report.withheld_items > 0 && ` · ${report.withheld_items} withheld (fewer than ${report.min_learners} learners)`}
            </p>
            <label className="mt-2 inline-flex items-center gap-2 text-sm text-gray-300">
              <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
              Show items with no flags too
            </label>

            {rows.length === 0 ? (
              <p className="mt-6 text-gray-300" data-testid="no-hotspots">
                {report.problems.length === 0
                  ? "Not enough learners yet: an item appears once enough learners have worked on it."
                  : "No hotspots: no item crosses a flag threshold."}
              </p>
            ) : (
              <ol className="mt-6 space-y-4">
                {rows.map((h) => (
                  <HotspotCard key={h.problem_id} h={h} />
                ))}
              </ol>
            )}

            <p className="mt-8 text-xs text-gray-400">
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

function HotspotCard({ h }: { h: Hotspot }) {
  const sev = severity(h.overload_rate);
  return (
    <li className="rounded-lg border border-slate-700 bg-slate-800/60 p-4" data-testid="hotspot">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-white">{headline(h)}</h2>
        <span className="text-xs text-gray-400">
          {h.skill ?? "—"} · difficulty {h.difficulty ?? "—"} · {h.learners} learners
        </span>
      </div>
      <div
        className="mt-3 h-2 w-full rounded bg-slate-700"
        role="meter"
        aria-label="Share of learners overloaded"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round((h.overload_rate ?? 0) * 100)}
      >
        <div className={`h-2 rounded ${BAR[sev]}`} style={{ width: pct(h.overload_rate ?? 0) }} />
      </div>
      <dl className="mt-3 grid grid-cols-2 sm:grid-cols-5 gap-2 text-sm">
        <Stat label="Overloaded" value={pct(h.overload_rate)} />
        <Stat label="Solved" value={pct(h.solve_rate)} />
        <Stat label="Median submissions" value={h.median_attempts == null ? "—" : String(h.median_attempts)} />
        <Stat label="Opened a hint" value={pct(h.hint_rate)} />
        <Stat label="Median minutes" value={h.median_minutes == null ? "—" : String(h.median_minutes)} />
      </dl>
      {h.reasons.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">
          {h.reasons.map((r) => (
            <li key={r.code} className="text-gray-200">
              <span className="font-medium">{r.text}.</span> <span className="text-gray-400">{r.suggest}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-gray-400">{label}</dt>
      <dd className="text-white">{value}</dd>
    </div>
  );
}
