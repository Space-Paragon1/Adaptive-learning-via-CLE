import { shouldAsk, suggestionFor } from "../lib/policyMoves";

describe("suggestionFor", () => {
  it("offers every support move and nothing for continue", () => {
    for (const a of ["worked_example", "parsons", "subgoals", "hint", "harder"] as const) {
      const s = suggestionFor({ action: a });
      expect(s?.title && s.body && s.accept).toBeTruthy();
    }
    expect(suggestionFor({ action: "continue" })).toBeNull();
  });
});

describe("shouldAsk", () => {
  it("throttles load-triggered suggestions only", () => {
    expect(shouldAsk("high_load", null, 0)).toBe(true);
    expect(shouldAsk("high_load", 0, 60_000)).toBe(false);
    expect(shouldAsk("high_load", 0, 90_000)).toBe(true);
    expect(shouldAsk("wrong_answer", 0, 1)).toBe(true);
  });
});
