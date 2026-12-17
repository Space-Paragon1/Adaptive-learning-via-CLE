"use client";

import { useEffect, useState } from "react";
import { API_BASE, getJSON } from "../../lib/api";
import { DownloadIcon, PageMessage } from "../../components/ui";
import Navbar from "../../components/Navbar";
import { hasRole, useAuth } from "../../context/AuthContext";
import AggregateStats from "../../components/dashboard/AggregateStats";
import SessionsTable from "../../components/dashboard/SessionsTable";
import LoadTimeline from "../../components/dashboard/LoadTimeline";
import FeatureCorrelation from "../../components/dashboard/FeatureCorrelation";
import ExperimentPanel from "../../components/dashboard/ExperimentPanel";
import ProblemLoadHeatmap from "../../components/dashboard/ProblemLoadHeatmap";
import type { ExperimentSummary } from "../../lib/dashboard";

interface AggregateData {
  total_sessions: number;
  total_events: number;
  total_users: number;
  mean_load_score: number | null;
}

interface CorrelationData {
  correlations: Record<string, number>;
  sample_size: number;
}

export default function DashboardPage() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <>
        <Navbar />
        <PageMessage>Loading...</PageMessage>
      </>
    );
  }
  if (!hasRole(user, "researcher")) {
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="mx-auto max-w-[1240px] px-6 py-12 outline-none">
          <h1 className="font-head text-display font-bold text-chalk">Researchers only</h1>
          <p className="mt-2 text-dust">
            {user
              ? "The analytics dashboard shows research data and needs the researcher role. Ask an admin to grant it."
              : "Log in with a researcher account to view the analytics dashboard."}
          </p>
        </main>
      </>
    );
  }
  return <DashboardContent />;
}

function DashboardContent() {
  const [aggregate, setAggregate] = useState<AggregateData | null>(null);
  const [correlations, setCorrelations] = useState<CorrelationData | null>(null);
  const [experiments, setExperiments] = useState<ExperimentSummary[]>([]);
  const [experimentId, setExperimentId] = useState<string | null>(null);
  const [selectedSession, setSelectedSession] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.allSettled([
      getJSON("/analytics/aggregate"),
      getJSON("/analytics/feature_correlations"),
      getJSON("/experiments"),
    ]).then(([aggResult, corrResult, expResult]) => {
      if (aggResult.status === "fulfilled") setAggregate(aggResult.value);
      if (corrResult.status === "fulfilled") setCorrelations(corrResult.value);
      if (expResult.status === "fulfilled") {
        const list: ExperimentSummary[] = expResult.value;
        setExperiments(list);
        // Default to the running experiment, else the newest.
        setExperimentId((list.find((e) => e.active) ?? list[0])?.id ?? null);
      }
      setLoading(false);
    });
  }, []);

  const what = (text: string) => (
    <p className="mb-4 max-w-prose text-small text-dust">
      <strong className="font-semibold text-chalk">What this shows:</strong> {text}
    </p>
  );

  return (
    <>
      <Navbar />
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1240px] space-y-8 px-6 py-10 outline-none">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-head text-display font-bold text-chalk">Analytics Dashboard</h1>
            <p className="mt-1 text-dust">Monitor sessions, cognitive load trends, and experiment results.</p>
          </div>
          <a href={`${API_BASE}/analytics/export/csv`} download className="btn btn-secondary">
            <DownloadIcon /> Export all events (CSV)
          </a>
        </div>

        {loading ? (
          <p className="text-dust">Loading aggregate stats...</p>
        ) : aggregate ? (
          <AggregateStats stats={aggregate} />
        ) : (
          <p className="text-error">Could not load aggregate stats.</p>
        )}

        {/* Experiment outcomes and balance: answers "did the arms differ?" first. */}
        <section className="panel p-6" aria-labelledby="exp-heading">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 id="exp-heading" className="font-head text-title font-bold text-chalk">Experiment</h2>
            {experiments.length > 0 && (
              <select
                aria-label="Experiment"
                value={experimentId ?? ""}
                onChange={(e) => setExperimentId(e.target.value || null)}
                className="field w-auto max-w-full"
              >
                <option value="">None: load for all sessions</option>
                {experiments.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                    {e.active ? " (running)" : ""}
                    {e.study ? " · study" : ""} · {e.participants} participants
                  </option>
                ))}
              </select>
            )}
          </div>
          {experimentId ? (
            <ExperimentPanel
              key={experimentId}
              experimentId={experimentId}
              anchor={Boolean(experiments.find((e) => e.id === experimentId)?.config?.study?.anchor_pairs)}
            />
          ) : (
            <p className="text-dust">
              {loading
                ? "Loading..."
                : experiments.length
                  ? "Choose an experiment to see its results."
                  : "No experiments yet. Create one with the command line (python -m app.cli experiments) and its results appear here."}
            </p>
          )}
        </section>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="panel p-6" aria-labelledby="heatmap-heading">
            <h2 id="heatmap-heading" className="mb-3 font-head text-title font-bold text-chalk">
              Load per problem
              <span className="sr-only">{experimentId ? ", by arm of the selected experiment" : ", all sessions"}</span>
            </h2>
            <ProblemLoadHeatmap key={experimentId ?? "all"} experimentId={experimentId} />
          </section>

          <section className="panel p-6" aria-labelledby="corr-heading">
            <h2 id="corr-heading" className="mb-3 font-head text-title font-bold text-chalk">Feature Correlations</h2>
            {what(
              "which signals move with the effort learners rated. Plus means the signal rises with effort, minus means it falls. Near 0 means little link.",
            )}
            {correlations ? (
              <FeatureCorrelation correlations={correlations.correlations} />
            ) : (
              <p className="text-dust">{loading ? "Loading..." : "No correlation data available."}</p>
            )}
            {correlations && correlations.sample_size > 0 && (
              <p className="mt-3 text-caption text-dust">From {correlations.sample_size} effort ratings.</p>
            )}
          </section>
        </div>

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <section className="panel p-6" aria-labelledby="sessions-heading">
            <h2 id="sessions-heading" className="mb-3 font-head text-title font-bold text-chalk">Sessions</h2>
            {what("one row per learner visit. Choose a row to see its load over time.")}
            <SessionsTable onSelectSession={setSelectedSession} selectedSessionId={selectedSession} />
          </section>

          <section className="panel p-6" aria-labelledby="timeline-heading">
            <h2 id="timeline-heading" className="mb-3 font-head text-title font-bold text-chalk">
              Load Timeline
              {selectedSession && (
                <span className="ml-2 font-mono text-ui font-normal text-dust">({selectedSession.slice(0, 8)})</span>
              )}
            </h2>
            {what("how estimated load changed during the chosen session.")}
            {selectedSession ? (
              <LoadTimeline sessionId={selectedSession} />
            ) : (
              <p className="py-6 text-dust">Select a session to view its load timeline.</p>
            )}
          </section>
        </div>
      </main>
    </>
  );
}
