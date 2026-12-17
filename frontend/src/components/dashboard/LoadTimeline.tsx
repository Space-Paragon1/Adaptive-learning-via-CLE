"use client";

import { useEffect, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
} from "recharts";
import { getJSON, errorMessage } from "../../lib/api";

interface TimelinePoint {
  ts_ms: number;
  seconds: number;
  load_score: number;
  label: string;
  confidence: number;
}

interface LoadTimelineProps {
  sessionId: string;
}

export default function LoadTimeline({ sessionId }: LoadTimelineProps) {
  // Results are keyed by session so "loading" is derived, not set inside the effect.
  const [result, setResult] = useState<{
    sessionId: string;
    points: TimelinePoint[];
    error: string | null;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    getJSON(`/analytics/sessions/${sessionId}/timeline`)
      .then((data: { session_id: string; points: TimelinePoint[] }) => {
        if (!cancelled) setResult({ sessionId, points: data.points, error: null });
      })
      .catch((err) => {
        if (!cancelled) setResult({ sessionId, points: [], error: errorMessage(err) });
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  const current = result?.sessionId === sessionId ? result : null;
  const loading = current === null;
  const points = current?.points ?? [];
  const error = current?.error ?? null;

  if (loading) return <p className="py-6 text-dust">Loading timeline...</p>;
  if (error) return <p className="py-6 text-error">Could not load the timeline: {error}</p>;
  if (points.length === 0) return <p className="py-6 text-dust">No load estimates for this session yet.</p>;

  const last = points[points.length - 1];
  return (
    <figure>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={points} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
          <CartesianGrid stroke="#345045" vertical={false} />
          <ReferenceLine y={0.33} stroke="#7C9788" strokeDasharray="3 4" />
          <ReferenceLine y={0.66} stroke="#7C9788" strokeDasharray="3 4" />
          <XAxis
            dataKey="seconds"
            type="number"
            domain={["dataMin", "dataMax"]}
            stroke="#7C9788"
            tick={{ fill: "#B3C2B7", fontSize: 12 }}
            tickFormatter={(s) => `${Math.round(Number(s) / 60)} min`}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0.165, 0.5, 0.83]}
            stroke="#7C9788"
            width={64}
            tick={{ fill: "#B3C2B7", fontSize: 12 }}
            tickFormatter={(v) => (Number(v) < 0.33 ? "Low" : Number(v) < 0.66 ? "Medium" : "High")}
          />
          <Tooltip
            contentStyle={{ backgroundColor: "#1B2D26", border: "1px solid #7C9788", borderRadius: 8, color: "#F3F1E7" }}
            labelStyle={{ color: "#B3C2B7" }}
            formatter={(value) => [Number(value ?? 0).toFixed(2), "Load"]}
            labelFormatter={(label) => `${(Number(label) / 60).toFixed(1)} min`}
          />
          <Line
            type="monotone"
            dataKey="load_score"
            stroke="#F3D67C"
            strokeWidth={2}
            dot={{ r: 2.5, fill: "#F3D67C", strokeWidth: 0 }}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
      <figcaption className="sr-only">
        Estimated load over {Math.round(last.seconds / 60)} minutes, {points.length} estimates, last one{" "}
        {last.load_score.toFixed(2)}.
      </figcaption>
    </figure>
  );
}
