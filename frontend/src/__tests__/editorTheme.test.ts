import { EDITOR_BACKGROUNDS, PALETTE, contrast } from "../lib/editorTheme";

describe("editor syntax colours", () => {
  it("computes WCAG contrast", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrast("#7d8799", "#282c34")).toBeCloseTo(3.86, 2);
  });

  it.each(Object.entries(PALETTE))("%s meets AA (4.5:1) on every editor background", (_name, colour) => {
    for (const bg of Object.values(EDITOR_BACKGROUNDS)) {
      expect(contrast(colour, bg)).toBeGreaterThanOrEqual(4.5);
    }
  });
});
