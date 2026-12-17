import { cellRgb, cellMix, textColor, FEATURE_LABELS } from "../components/dashboard/FeatureCorrelation";
import { contrast } from "../lib/editorTheme";

const hex = (rgb: number[]) => "#" + rgb.map((c) => c.toString(16).padStart(2, "0")).join("");

test("every correlation cell keeps WCAG AA contrast for its text", () => {
  for (let i = -100; i <= 100; i++) {
    const r = i / 100;
    expect(contrast(textColor(r), hex(cellRgb(r)))).toBeGreaterThanOrEqual(4.5);
  }
});

test("stronger links get more colour, and the sign picks the hue", () => {
  expect(cellMix(0)).toBe(0);
  expect(cellMix(0.5)).toBeGreaterThan(cellMix(0.1));
  expect(cellMix(-0.5)).toBe(cellMix(0.5));
  expect(cellRgb(0.9)[0]).toBeGreaterThan(cellRgb(-0.9)[0]); // pink has more red than blue
});

test("every feature the API sends has a plain name", () => {
  for (const f of ["compile_errors", "runtime_errors", "wrong", "correct", "hint_open", "pause_mean_ms",
    "delete_ratio", "face_present", "gaze_on_screen", "blink_rate", "head_motion", "away_events"]) {
    expect(FEATURE_LABELS[f]).toBeTruthy();
  }
});
