"use client";

import type { Problem } from "../lib/types";

// Keyed by skill id (backend/content/skills.yaml).
const CATEGORY_COLORS: Record<string, string> = {
  functions_arithmetic: "bg-green-600/20 text-green-400",
  conditionals: "bg-green-600/20 text-green-400",
  loops: "bg-teal-600/20 text-teal-400",
  strings: "bg-blue-600/20 text-blue-400",
  arrays: "bg-purple-600/20 text-purple-400",
  array_methods: "bg-purple-600/20 text-purple-400",
  objects_maps: "bg-indigo-600/20 text-indigo-400",
  recursion: "bg-orange-600/20 text-orange-400",
  sorting_searching: "bg-amber-600/20 text-amber-400",
  data_structures: "bg-red-600/20 text-red-400",
  dynamic_programming: "bg-rose-600/20 text-rose-400",
  matrices: "bg-cyan-600/20 text-cyan-400",
};

const skillName = (id: string) => id.replaceAll("_", " ");

function DifficultyStars({ level }: { level: number }) {
  return (
    <span className="text-amber-400" role="img" aria-label={`Difficulty ${level} of 5`}>
      {"★".repeat(level)}
      <span className="text-gray-400">{"★".repeat(5 - level)}</span>
    </span>
  );
}

export default function ProblemDescription({ problem }: { problem: Problem | null }) {
  if (!problem) {
    return (
      <div className="p-6 text-center text-gray-400">
        Loading problem...
      </div>
    );
  }

  const categoryClass = CATEGORY_COLORS[problem.category] || "bg-gray-600/20 text-gray-400";

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3 flex-wrap">
        <h2 className="text-lg font-bold text-white">{problem.title}</h2>
        <DifficultyStars level={problem.difficulty} />
        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${categoryClass}`}>
          {skillName(problem.category)}
        </span>
      </div>

      <p className="text-sm text-gray-300 leading-relaxed">{problem.description}</p>

      {problem.test_cases.length > 0 && (
        <div className="space-y-1">
          <h4 className="text-xs font-semibold text-gray-400 uppercase">Examples</h4>
          {problem.test_cases.slice(0, 2).map((tc, i) => (
            <div key={i} className="text-xs font-mono bg-slate-800 rounded px-3 py-1.5 text-gray-300">
              Input: {JSON.stringify(tc.input)} → Expected: {JSON.stringify(tc.expected)}
            </div>
          ))}
        </div>
      )}

      {problem.concepts.some((c) => c !== problem.category) && (
        <div className="flex gap-1.5 flex-wrap">
          {problem.concepts.filter((c) => c !== problem.category).map((c) => (
            <span key={c} className="text-[10px] px-2 py-0.5 rounded bg-slate-700 text-gray-400">
              {skillName(c)}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
