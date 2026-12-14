import { formatRemaining, msUntil } from "../lib/study";

describe("msUntil", () => {
  it("counts down from the server's clock, not the device's", () => {
    // Device clock is 1 h ahead of the server; the deadline is 10 min after server "now".
    const server = 1_000_000;
    const device = server + 3_600_000;
    expect(msUntil(server + 600_000, server, device, device)).toBe(600_000);
    expect(msUntil(server + 600_000, server, device, device + 60_000)).toBe(540_000);
  });

  it("never goes below zero", () => {
    expect(msUntil(100, 200, 0, 0)).toBe(0);
  });
});

describe("formatRemaining", () => {
  it.each([
    [0, "0:00"],
    [999, "0:01"],
    [65_000, "1:05"],
    [600_000, "10:00"],
    [3_725_000, "1:02:05"],
  ])("%i ms → %s", (ms, text) => {
    expect(formatRemaining(ms)).toBe(text);
  });
});
