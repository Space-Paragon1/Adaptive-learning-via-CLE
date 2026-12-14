import { MAX_WINDOW_MS, MIN_WINDOW_MS, PAAS_LABELS, PROBE_INTERVAL_MS, ProbeScheduler } from "../lib/experienceSampling";

const MIN = 60_000;

describe("ProbeScheduler", () => {
  it("prompts every 3 minutes, but only while the learner is working", () => {
    const s = new ProbeScheduler(0);
    expect(s.dueTimer(PROBE_INTERVAL_MS)).toBe(false); // never active
    s.activity(PROBE_INTERVAL_MS - 40_000);
    expect(s.dueTimer(PROBE_INTERVAL_MS)).toBe(false); // idle for 40 s
    s.activity(PROBE_INTERVAL_MS - 5_000);
    expect(s.dueTimer(PROBE_INTERVAL_MS - 1)).toBe(false); // not 3 min yet
    expect(s.dueTimer(PROBE_INTERVAL_MS)).toBe(true);
    s.prompted(PROBE_INTERVAL_MS);
    expect(s.dueTimer(PROBE_INTERVAL_MS + 10_000)).toBe(false); // just asked
  });

  it("asks after a solved problem unless it asked under a minute ago", () => {
    const s = new ProbeScheduler(0);
    expect(s.dueAfterProblem(30_000)).toBe(false);
    expect(s.dueAfterProblem(MIN)).toBe(true);
    s.prompted(2 * MIN);
    expect(s.dueAfterProblem(2 * MIN + 20_000)).toBe(false);
  });

  it("covers the time since the last prompt, clamped to 1-3 minutes", () => {
    const s = new ProbeScheduler(0);
    expect(s.prompted(20_000)).toBe(MIN_WINDOW_MS);
    expect(s.prompted(20_000 + 2 * MIN)).toBe(2 * MIN);
    expect(s.prompted(20_000 + 2 * MIN + 10 * MIN)).toBe(MAX_WINDOW_MS);
  });

  it("uses the 9-point Paas scale", () => {
    expect(PAAS_LABELS).toHaveLength(9);
    expect(PAAS_LABELS[4]).toBe("Neither low nor high mental effort");
  });
});
