import { cellOpacity, NEGATIVE_RGB, POSITIVE_RGB, textColor } from "../components/dashboard/FeatureCorrelation";

// WCAG relative luminance and contrast ratio.
function luminance([r, g, b]: number[]): number {
  const lin = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}
function contrast(a: number[], b: number[]): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const CARD = [30, 41, 59]; // slate-800, the dashboard card behind the cells
const TEXT: Record<string, number[]> = { "text-white": [255, 255, 255], "text-gray-200": [229, 231, 235] };

test("every correlation cell keeps WCAG AA contrast for its text", () => {
  for (let i = -100; i <= 100; i++) {
    const r = i / 100;
    const a = cellOpacity(r);
    const fg = r >= 0 ? POSITIVE_RGB : NEGATIVE_RGB;
    const bg = fg.map((c, k) => c * a + CARD[k] * (1 - a));
    expect(contrast(TEXT[textColor(r)], bg)).toBeGreaterThanOrEqual(4.5);
  }
});
