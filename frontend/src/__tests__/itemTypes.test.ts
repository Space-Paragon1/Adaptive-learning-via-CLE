import { assembleParsons, isStudyOnly, moveLine, stepOfLine, visibleLineCount } from "../lib/itemTypes";

describe("Parsons", () => {
  const lines = [
    { id: "a", text: "function f(x) {", indent: 0 },
    { id: "b", text: "return x;", indent: 2 },
    { id: "c", text: "}", indent: 0 },
  ];

  it("assembles lines at their own indent", () => {
    expect(assembleParsons(lines)).toBe("function f(x) {\n  return x;\n}\n");
  });

  it("moves a line without mutating, clamping at the ends", () => {
    expect(moveLine(lines, 2, 0).map((l) => l.id)).toEqual(["c", "a", "b"]);
    expect(moveLine(lines, 0, -5).map((l) => l.id)).toEqual(["a", "b", "c"]);
    expect(moveLine(lines, 0, 99).map((l) => l.id)).toEqual(["b", "c", "a"]);
    expect(lines.map((l) => l.id)).toEqual(["a", "b", "c"]);
    expect(moveLine(lines, 7, 0)).toBe(lines);
  });
});

describe("walkthrough", () => {
  // signature (0), step 1 = lines 1-2, step 2 = lines 3-4, closing brace line 5
  const steps = [{ start: 1, end: 3 }, { start: 3, end: 5 }];

  it("reveals the signature, then each step, then everything", () => {
    expect(visibleLineCount(steps, 0, 6)).toBe(1);
    expect(visibleLineCount(steps, 1, 6)).toBe(3);
    expect(visibleLineCount(steps, 2, 6)).toBe(6);
    expect(visibleLineCount([], 0, 6)).toBe(6);
  });

  it("maps lines to steps", () => {
    expect([0, 1, 2, 3, 5].map((l) => stepOfLine(steps, l))).toEqual([-1, 0, 0, 1, 1]);
  });

  it("only worked examples and walkthroughs are study-only", () => {
    expect(isStudyOnly("worked") && isStudyOnly("subgoals")).toBe(true);
    expect(isStudyOnly("parsons") || isStudyOnly("faded") || isStudyOnly("full")).toBe(false);
  });
});
