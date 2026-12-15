import { heatColor, pct, withCi } from "../lib/dashboard";
import { contrast } from "../lib/editorTheme";

function hslToHex(css: string): string {
  const [h, s, l] = css.match(/[\d.]+/g)!.map(Number);
  const a = (s / 100) * Math.min(l / 100, 1 - l / 100);
  const f = (n: number) => {
    const k = (n + h / 30) % 12;
    const v = l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1));
    return Math.round(v * 255).toString(16).padStart(2, "0");
  };
  return `#${f(0)}${f(8)}${f(4)}`;
}

describe("dashboard formatting", () => {
  it("formats fractions as percentages", () => {
    expect(pct(0.425)).toBe("43%");
    expect(pct(0.425, 1)).toBe("42.5%");
    expect(pct(null)).toBe("–");
    expect(pct(undefined)).toBe("–");
  });

  it("shows a mean with its confidence interval", () => {
    expect(withCi(0.31, [0.12, 0.5])).toBe("0.31 [0.12, 0.50]");
    expect(withCi(0.31, null)).toBe("0.31");
    expect(withCi(null, null)).toBe("–");
  });

  it("maps load from green to red and clamps out-of-range values", () => {
    expect(heatColor(0)).toBe("hsl(130 65% 27%)");
    expect(heatColor(1)).toBe("hsl(0 65% 27%)");
    expect(heatColor(0.5)).toBe("hsl(65 65% 27%)");
    expect(heatColor(-2)).toBe(heatColor(0));
    expect(heatColor(7)).toBe(heatColor(1));
  });

  it("keeps white cell text at WCAG AA contrast across the scale", () => {
    for (let v = 0; v <= 1; v += 0.05) {
      expect(contrast("#ffffff", hslToHex(heatColor(v)))).toBeGreaterThanOrEqual(4.5);
    }
  });
});
