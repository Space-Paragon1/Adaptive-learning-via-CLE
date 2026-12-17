"use client";

interface FeatureCorrelationProps {
  correlations: Record<string, number>;
}

// Plus is pink (load.high), minus is blue (load.low), mixed into the ledge colour by strength.
// Weak links stay dark with chalk text; from |r| 0.2 the cell jumps to a light mix with dark ink,
// so the text keeps at least 4.5:1 contrast at every strength (WCAG 1.4.3). Tested in __tests__.
export const POSITIVE_RGB = [0xf2, 0xb3, 0xc6];
export const NEGATIVE_RGB = [0x9f, 0xd0, 0xea];
export const BASE_RGB = [0x2c, 0x44, 0x39];
export const CHALK = "#F3F1E7";
export const INK = "#1A241C";
const STRONG = 0.2;

/** How much of the signal colour is mixed in (0-1). */
export function cellMix(r: number): number {
  const a = Math.min(Math.abs(r), 1);
  return a < STRONG ? a * 1.5 : Math.min(1, 0.7 + (a - STRONG));
}

export function cellRgb(r: number): number[] {
  const m = cellMix(r);
  const fg = r >= 0 ? POSITIVE_RGB : NEGATIVE_RGB;
  return fg.map((c, k) => Math.round(c * m + BASE_RGB[k] * (1 - m)));
}

export function cellColor(r: number): string {
  return `rgb(${cellRgb(r).join(", ")})`;
}

export function textColor(r: number): string {
  return Math.abs(r) < STRONG ? CHALK : INK;
}

// Plain names for the features the API correlates with rated effort.
export const FEATURE_LABELS: Record<string, string> = {
  compile_errors: "Compile errors",
  runtime_errors: "Runtime errors",
  wrong: "Wrong answers",
  correct: "Correct answers",
  hint_open: "Hints opened",
  pause_mean_ms: "Long pauses",
  delete_ratio: "Share of text deleted",
  face_present: "Face in view",
  gaze_on_screen: "Gaze on screen",
  blink_rate: "Blink rate",
  head_motion: "Head movement",
  away_events: "Looking away",
};

const signed = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}`;

export default function FeatureCorrelation({ correlations }: FeatureCorrelationProps) {
  const entries = Object.entries(correlations).sort((a, b) => b[1] - a[1]);

  if (entries.length === 0) {
    return <p className="py-6 text-dust">No correlation data yet. It appears once learners have rated their effort.</p>;
  }

  return (
    <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      {entries.map(([feature, value]) => (
        <li
          key={feature}
          className="rounded-inset px-3 py-2.5"
          style={{ backgroundColor: cellColor(value), color: textColor(value) }}
        >
          <div className="text-small font-semibold">{FEATURE_LABELS[feature] ?? feature}</div>
          <div className="mt-1 flex items-baseline justify-between gap-2">
            <span className="text-title font-semibold" aria-label={`r = ${value.toFixed(2)}`}>
              {signed(value)}
            </span>
            <span className="truncate font-mono text-caption" title={feature}>{feature}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}
