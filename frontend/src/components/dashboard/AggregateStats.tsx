"use client";

interface AggregateStatsProps {
  stats: {
    total_sessions: number;
    total_events: number;
    total_users: number;
    // Null until learners have rated their effort.
    mean_load_score: number | null;
  };
}

const cards = [
  { key: "total_sessions", label: "Total Sessions" },
  { key: "total_events", label: "Total Events" },
  { key: "total_users", label: "Total Users" },
  { key: "mean_load_score", label: "Mean Load Score" },
] as const;

export default function AggregateStats({ stats }: AggregateStatsProps) {
  const format = (key: string, value: number | null) =>
    value == null ? "–" : key === "mean_load_score" ? value.toFixed(2) : value.toLocaleString();

  return (
    <dl className="grid grid-cols-2 gap-y-4 border-y border-line py-5 lg:grid-cols-4">
      {cards.map(({ key, label }) => (
        <div key={key} className="flex flex-col-reverse">
          <dt className="text-small text-dust">{label}</dt>
          <dd className="font-sans text-[32px] font-semibold leading-10 text-chalk">{format(key, stats[key])}</dd>
        </div>
      ))}
    </dl>
  );
}
