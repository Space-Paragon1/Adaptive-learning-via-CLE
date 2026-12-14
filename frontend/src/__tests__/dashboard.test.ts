import { heatColor, pct, withCi } from "../lib/dashboard";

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
    expect(heatColor(0)).toBe("hsl(130 65% 32%)");
    expect(heatColor(1)).toBe("hsl(0 65% 32%)");
    expect(heatColor(0.5)).toBe("hsl(65 65% 32%)");
    expect(heatColor(-2)).toBe(heatColor(0));
    expect(heatColor(7)).toBe(heatColor(1));
  });
});
