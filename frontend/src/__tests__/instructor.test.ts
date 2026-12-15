import { flagged, headline, pct, severity, type Hotspot, type HotspotReport } from "../lib/instructor";
import { hasRole } from "../context/AuthContext";

function hotspot(over: Partial<Hotspot>): Hotspot {
  return {
    problem_id: "p",
    title: "Item",
    skill: "loops",
    difficulty: 2,
    learners: 6,
    overload_rate: 0,
    high_share: 0,
    solve_rate: 1,
    median_attempts: 1,
    hint_rate: 0,
    median_minutes: 1,
    top_error: null,
    item_types: {},
    reasons: [],
    ...over,
  };
}

describe("instructor hotspots", () => {
  it("formats shares as percentages", () => {
    expect(pct(0.6)).toBe("60%");
    expect(pct(null)).toBe("—");
  });

  it("bands severity by the share overloaded", () => {
    expect(severity(0.6)).toBe("high");
    expect(severity(0.25)).toBe("medium");
    expect(severity(0.1)).toBe("low");
    expect(severity(null)).toBe("none");
  });

  it("leads with the overload share", () => {
    expect(headline(hotspot({ title: "Problem 14", overload_rate: 0.6 }))).toBe(
      "Problem 14 overloads 60% of learners",
    );
    const r = { code: "unsolved" as const, text: "only 30% of learners solved it", suggest: "" };
    expect(headline(hotspot({ title: "X", reasons: [r] }))).toBe("X: only 30% of learners solved it");
    expect(headline(hotspot({ title: "Y" }))).toBe("Y: no problems detected");
  });

  it("keeps only flagged items, in order", () => {
    const r = { code: "hints" as const, text: "t", suggest: "s" };
    const report = {
      problems: [hotspot({ problem_id: "a", reasons: [r] }), hotspot({ problem_id: "b" })],
    } as HotspotReport;
    expect(flagged(report).map((h) => h.problem_id)).toEqual(["a"]);
  });

  it("ranks instructors between students and researchers", () => {
    const u = (role: "student" | "instructor" | "researcher") => ({
      id: "1",
      email: "e",
      display_name: "d",
      role,
    });
    expect(hasRole(u("instructor"), "instructor")).toBe(true);
    expect(hasRole(u("instructor"), "researcher")).toBe(false);
    expect(hasRole(u("student"), "instructor")).toBe(false);
    expect(hasRole(u("researcher"), "instructor")).toBe(true);
  });
});
