"use client";

import type { LoadEstimate } from "../lib/types";
import { TickArc } from "./ui";

/** One point of the load trend: when (device ms) and the score (0..1). */
export interface LoadPoint {
  at: number;
  score: number;
}

export const TREND_WINDOW_MS = 10 * 60_000;

/** Adds a reading to the trend: at most one point a minute, none older than 10 minutes. */
export function addTrendPoint(history: LoadPoint[], score: number, now: number): LoadPoint[] {
  const kept = history.filter((p) => now - p.at <= TREND_WINDOW_MS);
  const last = kept[kept.length - 1];
  if (last && now - last.at < 60_000) return [...kept.slice(0, -1), { at: last.at, score }];
  return [...kept, { at: now, score }];
}

// Cut-offs as before: below 0.33 Low, below 0.66 Medium, else High.
export function levelOf(score: number): "low" | "medium" | "high" {
  if (score < 0.33) return "low";
  if (score < 0.66) return "medium";
  return "high";
}

export const LEVEL = {
  low: { word: "Low", note: "Plenty of room to think.", color: "#9FD0EA", text: "text-load-low" },
  medium: { word: "Medium", note: "A steady, productive stretch.", color: "#C3BBF4", text: "text-load-medium" },
  high: { word: "High", note: "This one is asking a lot.", color: "#F2B3C6", text: "text-load-high" },
} as const;

function Trend({ history, now, color }: { history: LoadPoint[]; now: number; color: string }) {
  const w = 240;
  const h = 40;
  const pts = history
    .filter((p) => now - p.at <= TREND_WINDOW_MS)
    .map((p) => {
      const x = w - ((now - p.at) / TREND_WINDOW_MS) * w;
      const y = h - 4 - p.score * (h - 8);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
  return (
    <div className="w-full">
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="h-10 w-full" aria-hidden="true">
        {pts.length > 1 && (
          <polyline points={pts.join(" ")} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
        )}
        <line x1="0" y1={h - 0.5} x2={w} y2={h - 0.5} stroke="#4A6A5C" strokeWidth="1" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="flex justify-between text-caption text-dust" aria-hidden="true">
        <span>10 min ago</span>
        <span>now</span>
      </div>
    </div>
  );
}

/**
 * The cognitive load gauge. From 1280 px it fills the top of the left column; below that it is a
 * strip under the top bar (the arc, the word and the trend side by side).
 * What the tutor does about load is the policy's job (app/policy.py); the gauge only shows it.
 */
export default function LoadGauge({
  load,
  history = [],
  now,
}: {
  load: LoadEstimate | null;
  history?: LoadPoint[];
  /** The time the trend ends at; by default the latest reading. */
  now?: number;
}) {
  const end = now ?? history[history.length - 1]?.at ?? 0;
  const level = load ? levelOf(load.load_score) : null;
  const l = level ? LEVEL[level] : null;
  const score100 = load ? Math.round(load.load_score * 100) : null;

  return (
    <section
      aria-labelledby="load-title"
      className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line px-4 py-4 xl:flex-col xl:items-stretch xl:gap-1 xl:px-4 xl:pb-5 xl:pt-5"
    >
      <div className="grid grid-cols-[auto_auto] items-center gap-x-4 xl:grid-cols-1 xl:justify-items-center xl:gap-0">
        <h2
          id="load-title"
          className="col-start-2 row-start-1 self-end text-small font-semibold text-chalk xl:col-start-1 xl:mb-2 xl:font-head xl:text-[17px] xl:font-bold"
        >
          Cognitive Load
        </h2>
        <div className="relative col-start-1 row-span-2 row-start-1 xl:row-span-1 xl:row-start-2">
          <TickArc
            score100={score100}
            color={l?.color ?? "#4A6A5C"}
            size={240}
            strokeWidth={5}
            className="hidden xl:block"
          />
          <TickArc score100={score100} color={l?.color ?? "#4A6A5C"} size={110} strokeWidth={7} className="xl:hidden" />
          <div aria-hidden="true" className="absolute inset-x-0 bottom-0 hidden flex-col items-center xl:flex">
            {l ? (
              <>
                <span className={`font-head text-gauge font-bold ${l.text}`}>{l.word}</span>
                <span className="text-small text-dust">{score100} of 100</span>
              </>
            ) : (
              <span className="font-head text-[20px] font-semibold text-chalk">Collecting data…</span>
            )}
          </div>
        </div>
        {/* Strip layout: the word beside the arc. */}
        <div className="col-start-2 row-start-2 self-start xl:hidden" aria-hidden="true">
          {l ? (
            <span className="flex flex-wrap items-baseline gap-x-2">
              <span className={`font-head text-[28px] font-bold leading-8 ${l.text}`}>{l.word}</span>
              <span className="whitespace-nowrap text-small text-dust">{score100} of 100</span>
            </span>
          ) : (
            <span className="font-head text-heading font-semibold text-chalk">Collecting data…</span>
          )}
        </div>
      </div>

      <p className="sr-only">
        {load && l ? `Cognitive load ${score100} out of 100: ${l.word.toLowerCase()}` : "Cognitive load: collecting data"}
      </p>
      <div className="min-w-[200px] flex-1 xl:mt-2 xl:w-full xl:flex-none">
        {load && l ? <Trend history={history} now={end} color={l.color} /> : null}
      </div>

      <div className="w-full text-left xl:mt-2 xl:text-center">
        {load && l ? (
          <>
            <p className="hidden text-small text-chalk xl:block">{l.note}</p>
            <p className="hidden text-caption text-dust xl:block">Confidence: {(load.confidence * 100).toFixed(0)}%</p>
          </>
        ) : (
          <p className="text-caption text-dust xl:text-small">Your level appears after a little typing.</p>
        )}
        {load?.on_device && (
          <p className="text-caption text-dust" data-testid="load-on-device">
            Estimated on this device
          </p>
        )}
      </div>
    </section>
  );
}
