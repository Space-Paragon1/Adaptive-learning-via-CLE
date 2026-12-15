import { readFileSync } from "node:fs";
import path from "node:path";
import {
  CLIP, IDENTITY, MIN_PAIRS, OnDeviceEngine, WEBCAM_COLUMNS, WEBCAM_FEATURES, calibrate, emptyStore, estimate,
  federatedUpdate, fitCalibration, heuristic, predict, round4, webcamColumns, webcamWindow,
  type PortableModel,
} from "../lib/onDevice";
import type { WebcamFeature } from "../lib/types";

// Written by backend/scripts/make_on_device_fixture.py from the server's own code.
const fx = JSON.parse(readFileSync(path.join(__dirname, "fixtures", "on_device.json"), "utf8"));

/** Exactly equal, treating -0 and 0 alike. */
function same(a: Record<string, number>, b: Record<string, number>) {
  expect(Object.keys(a).sort()).toEqual(Object.keys(b).sort());
  for (const k of Object.keys(b)) {
    if (a[k] - b[k] !== 0) throw new Error(`${k}: got ${a[k]}, server ${b[k]}`);
  }
}

describe("matches the server exactly", () => {
  test("webcam column names", () => {
    expect(WEBCAM_COLUMNS).toEqual(fx.webcam_columns);
    expect([...WEBCAM_FEATURES]).toEqual(fx.webcam_features);
    for (const c of WEBCAM_COLUMNS) expect(fx.feature_columns).toContain(c);
  });

  test.each(fx.webcam.map((c: unknown, i: number) => [i, c]) as [number, unknown][])("webcam columns, case %i", (_i, c) => {
    const { rows, baseline, t, expected, window_10s } = c as {
      rows: WebcamFeature[]; baseline: never[]; t: number; expected: Record<string, number>;
      window_10s: Record<string, number>;
    };
    same(webcamWindow(rows, t, 10_000), window_10s);
    same(webcamColumns(rows, baseline, t), expected);
  });

  test.each(fx.models.map((m: { model: PortableModel }) => [m.model.kind, m]) as [string, unknown][])("%s model", (_k, m) => {
    const { model, inputs, expected } = m as { model: PortableModel; inputs: Record<string, number>[]; expected: number[] };
    inputs.forEach((x, i) => expect(predict(model, x)).toBe(expected[i]));
  });

  test("heuristic", () => {
    for (const c of fx.heuristic) {
      expect(heuristic(c.features)).toEqual(c.expected);
      // With no calibration, estimate() without a model is the heuristic.
      expect(estimate(c.features, null)).toEqual(c.expected);
    }
  });
});

test("round4 rounds like Python, ties to even", () => {
  // [x, Python's round(x, 4)]
  const cases: [number, number][] = [[0.03125, 0.0312], [-0.03125, -0.0312], [0.03135, 0.0314], [-0.00015, -0.0001], [1.23456789, 1.2346], [-4.99999, -5.0], [5e-05, 0.0001], [2.71875, 2.7188], [0.09375, 0.0938], [-1.00005, -1.0001], [3.0, 3.0], [0.123449999, 0.1234]];
  for (const [x, want] of cases) expect(round4(x)).toBe(want);
});

describe("calibration", () => {
  const pairs = (a: number, b: number) =>
    [0.1, 0.3, 0.5, 0.7, 0.9, 0.2, 0.8].map((s) => ({ score: s, effort: Math.max(0, Math.min(1, a * s + b)) }));

  // How far a calibration's line is from the learner's own ratings.
  const err = (c: { slope: number; intercept: number }, ps: { score: number; effort: number }[]) =>
    ps.reduce((s, p) => s + (calibrate(p.score, c) - p.effort) ** 2, 0);

  test("needs a few ratings, then moves toward the learner but not all the way", () => {
    expect(fitCalibration(pairs(1.5, -0.1).slice(0, MIN_PAIRS - 1))).toEqual(IDENTITY);
    const ps = pairs(1.2, 0.1);
    const c = fitCalibration(ps);
    expect(err(c, ps)).toBeLessThan(err(IDENTITY, ps));
    expect(err(c, ps)).toBeGreaterThan(0);
    // More ratings: closer to the learner's own line.
    const more = [...ps, ...ps, ...ps];
    expect(err(fitCalibration(more), ps)).toBeLessThan(err(c, ps));
  });

  test("shrinks toward the shared calibration, and stays in bounds", () => {
    const shared = { slope: 0.8, intercept: 0.1 };
    expect(fitCalibration(pairs(0.8, 0.1), shared).slope).toBeCloseTo(0.8, 5);
    const wild = fitCalibration([{ score: 0.1, effort: 1 }, { score: 0.9, effort: 0 }, { score: 0.5, effort: 0.5 }]);
    expect(wild.slope).toBeGreaterThanOrEqual(0.25);
    expect(calibrate(0.9, { slope: 2, intercept: 0.5 })).toBe(1);
  });

  test("a federated update is clipped and noised", () => {
    const zero = () => 0.5; // cos(pi) = -1 ... a fixed draw
    const u = federatedUpdate({ slope: 3, intercept: 1 }, IDENTITY, () => 0);
    expect(Number.isFinite(u.d_slope)).toBe(true);
    // With the noise taken out the move is clipped to CLIP.
    const noise = federatedUpdate(IDENTITY, IDENTITY, zero);
    const clipped = federatedUpdate({ slope: 3, intercept: 1 }, IDENTITY, zero);
    const dx = clipped.d_slope - noise.d_slope, dy = clipped.d_intercept - noise.d_intercept;
    expect(Math.hypot(dx, dy)).toBeCloseTo(CLIP, 10);
    expect(dx / dy).toBeCloseTo(2, 10);
    // Real draws differ between calls.
    expect(federatedUpdate(IDENTITY, IDENTITY)).not.toEqual(federatedUpdate(IDENTITY, IDENTITY));
  });
});

describe("OnDeviceEngine", () => {
  const frame = (ts: number, face = 1): WebcamFeature => ({
    ts_ms: ts, face_present: face, gaze_on_screen: 0.9, gaze_dispersion: 0.05, blink_rate: 15, head_motion: 0.2,
    away_events: 0, calibrated: true,
  });

  test("fills in the webcam columns the server left at 0", () => {
    const e = new OnDeviceEngine(emptyStore());
    for (let t = 0; t <= 30_000; t += 2000) e.add(frame(t));
    const server = Object.fromEntries(fx.feature_columns.map((c: string) => [c, 0]));
    server.compile_errors = 2;
    const est = e.estimate(server, 30_000);
    // The heuristic, with the camera's gaze and face presence lowering the score.
    expect(est.score).toBeLessThan(heuristic(server).score);
    expect(est.confidence).toBeGreaterThan(heuristic(server).confidence);
  });

  test("baseline grows only while the camera runs, up to 18 windows", () => {
    const e = new OnDeviceEngine(emptyStore());
    expect(e.sampleBaseline(10_000)).toBe(false);
    for (let t = 0; t <= 400_000; t += 2000) {
      e.add(frame(t));
      if (t % 10_000 === 0 && t > 0) e.sampleBaseline(t);
    }
    expect(e.store.baseline).toHaveLength(18);
  });

  test("ratings become calibration pairs, shared only when opted in", () => {
    const e = new OnDeviceEngine(emptyStore());
    for (let t = 0; t <= 60_000; t += 2000) e.add(frame(t));
    const server = Object.fromEntries(fx.feature_columns.map((c: string) => [c, 0]));
    for (let t = 10_000; t <= 60_000; t += 3000) e.estimate(server, t);
    expect(e.addRating(5_000, 1_000, 9)).toBe(false); // no estimate in that window
    for (let i = 0; i < MIN_PAIRS; i++) expect(e.addRating(60_000, 30_000, 9)).toBe(true);
    expect(e.calibration.intercept).toBeGreaterThan(0); // they find it harder than estimated
    expect(e.shareable()).toBeNull();
    e.store.share = true;
    const u = e.shareable(() => 0.5);
    expect(u?.model_version).toBe("heuristic");
    expect(e.toLoad(e.estimate(server, 60_000)).on_device).toBe(true);
  });
});
