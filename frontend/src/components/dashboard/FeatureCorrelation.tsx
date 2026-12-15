"use client";

interface FeatureCorrelationProps {
  correlations: Record<string, number>;
}

// Dark green / dark red, so the text on them keeps at least 4.5:1 contrast at every
// strength (WCAG 1.4.3); the cells sit on the slate-800 card. Tested in __tests__.
export const POSITIVE_RGB = [22, 101, 52]; // green-800
export const NEGATIVE_RGB = [153, 27, 27]; // red-800

export function cellOpacity(r: number): number {
  return Math.round(Math.min(Math.abs(r), 1) * 100) / 100;
}

export function cellColor(r: number): string {
  const [red, green, blue] = r >= 0 ? POSITIVE_RGB : NEGATIVE_RGB;
  return `rgba(${red}, ${green}, ${blue}, ${cellOpacity(r).toFixed(2)})`;
}

export function textColor(r: number): string {
  return Math.abs(r) > 0.5 ? "text-white" : "text-gray-200";
}

export default function FeatureCorrelation({
  correlations,
}: FeatureCorrelationProps) {
  const entries = Object.entries(correlations);

  if (entries.length === 0) {
    return (
      <div className="flex items-center justify-center py-12 text-gray-400">
        No correlation data available.
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
      {entries.map(([feature, value]) => (
        <div
          key={feature}
          className={`rounded-lg p-3 text-center border border-slate-600 ${textColor(value)}`}
          style={{ backgroundColor: cellColor(value) }}
        >
          <div className="text-xs font-medium truncate" title={feature}>
            {feature}
          </div>
          <div className="text-lg font-bold mt-1">{value.toFixed(3)}</div>
        </div>
      ))}
    </div>
  );
}
