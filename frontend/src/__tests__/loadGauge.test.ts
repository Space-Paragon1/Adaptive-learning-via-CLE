import { addTrendPoint, levelOf, LEVEL, TREND_WINDOW_MS } from "../components/LoadGauge";
import { TICKS, tickLit } from "../components/ui";
import { contrast } from "../lib/editorTheme";

describe("gauge ticks", () => {
  it("has 31 ticks and lights tick i when i/30*100 <= score", () => {
    expect(TICKS).toBe(31);
    const lit = (score: number) => Array.from({ length: TICKS }, (_, i) => tickLit(i, score)).filter(Boolean).length;
    expect(lit(0)).toBe(1);
    expect(lit(50)).toBe(16);
    expect(lit(100)).toBe(31);
  });
});

describe("load levels", () => {
  it("keeps the old cut-offs", () => {
    expect(levelOf(0.329)).toBe("low");
    expect(levelOf(0.33)).toBe("medium");
    expect(levelOf(0.659)).toBe("medium");
    expect(levelOf(0.66)).toBe("high");
  });

  it("draws every level colour at 4.5:1 or more on the page background", () => {
    for (const l of Object.values(LEVEL)) expect(contrast(l.color, "#14221D")).toBeGreaterThanOrEqual(4.5);
  });
});

describe("trend history", () => {
  const MIN = 60_000;
  it("keeps one point a minute, updating the last one within the minute", () => {
    let h = addTrendPoint([], 0.2, 0);
    h = addTrendPoint(h, 0.3, 30_000);
    expect(h).toEqual([{ at: 0, score: 0.3 }]);
    h = addTrendPoint(h, 0.5, MIN);
    expect(h).toHaveLength(2);
  });

  it("drops points older than ten minutes", () => {
    let h = addTrendPoint([], 0.2, 0);
    h = addTrendPoint(h, 0.4, TREND_WINDOW_MS + MIN);
    expect(h).toEqual([{ at: TREND_WINDOW_MS + MIN, score: 0.4 }]);
  });
});
