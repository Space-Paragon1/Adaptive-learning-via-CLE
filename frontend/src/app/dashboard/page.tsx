"use client";

import { useEffect, useState } from "react";
import { getJSON } from "../../lib/api";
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
        <main id="main" tabIndex={-1} className="outline-none max-w-7xl mx-auto px-4 py-8 text-gray-400">Loading...</main>
      </>
    );
  }
  if (!hasRole(user, "researcher")) {
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="outline-none max-w-7xl mx-auto px-4 py-8">
          <h1 className="text-2xl font-bold text-white">Researchers only</h1>
          <p className="mt-2 text-gray-400">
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

  return (
    <>
      <Navbar />
      <main id="main" tabIndex={-1} className="outline-none max-w-7xl mx-auto px-4 py-8 space-y-8">
        {/* Page title */}
        <div>
          <h1 className="text-3xl font-bold text-white">Analytics Dashboard</h1>
          <p className="mt-1 text-gray-400">
            Monitor sessions, cognitive load trends, and experiment results.
          </p>
        </div>

        {/* Aggregate stat cards */}
        {loading ? (
          <div className="text-gray-400">Loading aggregate stats...</div>
        ) : aggregate ? (
          <AggregateStats stats={aggregate} />
        ) : (
          <div className="text-gray-400">Could not load aggregate stats.</div>
        )}

        {/* Sessions table */}
        <section className="bg-slate-800 border border-slate-700 rounded-xl p-6">
          <h2 className="text-xl font-semibold text-white mb-4">Sessions</h2>
          <SessionsTable
            onSelectSession={setSelectedSession}
            selectedSessionId={selectedSession}
          />
        </section>

        {/* Grid: Timeline, Correlations */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Load Timeline */}
          <section className="bg-slate-800 border border-slate-700 rounded-xl p-6">
            <h2 className="text-xl font-semibold text-white mb-4">
              Load Timeline
              {selectedSession && (
                <span className="ml-2 text-sm font-mono text-gray-400">
                  ({selectedSession.slice(0, 8)})
                </span>
              )}
            </h2>
            {selectedSession ? (
              <LoadTimeline sessionId={selectedSession} />
            ) : (
              <div className="flex items-center justify-center py-12 text-gray-400">
                Select a session above to view its load timeline.
              </div>
            )}
          </section>

          {/* Feature Correlations */}
          <section className="bg-slate-800 border border-slate-700 rounded-xl p-6">
            <h2 className="text-xl font-semibold text-white mb-4">
              Feature Correlations
            </h2>
            {correlations ? (
              <FeatureCorrelation correlations={correlations.correlations} />
            ) : (
              <div className="flex items-center justify-center py-12 text-gray-400">
                {loading ? "Loading..." : "No correlation data available."}
              </div>
            )}
          </section>

        </div>

        {/* Experiment outcomes and balance */}
        <section className="bg-slate-800 border border-slate-700 rounded-xl p-6 space-y-5" aria-labelledby="exp-heading">
          <div className="flex items-center gap-4 flex-wrap">
            <h2 id="exp-heading" className="text-xl font-semibold text-white">Experiment</h2>
            {experiments.length > 0 && (
              <select
                aria-label="Experiment"
                value={experimentId ?? ""}
                onChange={(e) => setExperimentId(e.target.value || null)}
                className="bg-slate-900 border border-slate-600 rounded-lg px-3 py-1.5 text-sm text-gray-200"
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
            <div className="text-gray-400">
              {loading ? "Loading..." : experiments.length ? "Choose an experiment to see its results." : "No experiments yet."}
            </div>
          )}
        </section>

        {/* Per-problem load */}
        <section className="bg-slate-800 border border-slate-700 rounded-xl p-6 space-y-4" aria-labelledby="heatmap-heading">
          <h2 id="heatmap-heading" className="text-xl font-semibold text-white">
            Load per problem
            <span className="ml-2 text-sm font-normal text-gray-400">
              {experimentId ? "by arm of the selected experiment" : "all sessions"}
            </span>
          </h2>
          <ProblemLoadHeatmap key={experimentId ?? "all"} experimentId={experimentId} />
        </section>
      </main>
    </>
  );
}
