import { HEAT_INK, heatColor, loadTableRows, loadWord, outcomesRows, pct, toCsv, withCi } from "../lib/dashboard";
import { contrast } from "../lib/editorTheme";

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

  it("maps load from blue to pink and clamps out-of-range values", () => {
    expect(heatColor(0)).toBe("#9FD0EA");
    expect(heatColor(0.5)).toBe("#C3BBF4");
    expect(heatColor(1)).toBe("#F2B3C6");
    expect(heatColor(-2)).toBe(heatColor(0));
    expect(heatColor(7)).toBe(heatColor(1));
    expect(heatColor(NaN)).toBe(heatColor(0));
  });

  it("keeps the dark cell text at WCAG AA contrast across the scale", () => {
    for (let v = 0; v <= 1; v += 0.05) {
      expect(contrast(HEAT_INK, heatColor(v))).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("uses the gauge cut-offs for load words", () => {
    expect(loadWord(0.32)).toBe("Low");
    expect(loadWord(0.33)).toBe("Medium");
    expect(loadWord(0.66)).toBe("High");
  });
});

describe("CSV export", () => {
  it("quotes commas, quotes and newlines and neutralises formulas", () => {
    expect(toCsv([["a", 1, null], ['say "hi", ok', "=SUM(A1)", "two\nlines"]])).toBe(
      'a,1,\r\n"say ""hi"", ok",\'=SUM(A1),"two\nlines"\r\n',
    );
    expect(toCsv([[-0.5]])).toBe("-0.5\r\n");
  });

  it("writes one outcome row per arm", () => {
    const rows = outcomesRows({
      hints: { participants: 3, sessions: 4, exposures: 4, total_submissions: 9, correct_submissions: 5 },
    });
    expect(rows[0][0]).toBe("arm");
    expect(rows[1].slice(0, 5)).toEqual(["hints", 3, 4, 9, 5]);
    expect(rows[1]).toHaveLength(rows[0].length);
  });

  it("writes the load table in long format and skips empty cells", () => {
    const rows = loadTableRows({
      step_s: 10,
      sessions: 2,
      columns: ["a", "b"],
      problems: [{ problem_id: "p1", title: "Sum", difficulty: 1, cells: { a: { samples: 5, learners: 2, mean_load: 0.4, high_share: 0.1 } } }],
    });
    expect(rows).toEqual([
      ["problem_id", "title", "difficulty", "arm", "mean_load", "high_share", "learners", "samples"],
      ["p1", "Sum", 1, "a", 0.4, 0.1, 2, 5],
    ]);
  });
});
