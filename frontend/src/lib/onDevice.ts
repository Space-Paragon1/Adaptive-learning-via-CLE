/**
 * On-device privacy mode: the camera's features never leave this browser.
 *
 * The server (backend/app/on_device.py) returns the model's input features as it sees
 * them, from telemetry only, so every webcam column is 0. This module fills in those
 * columns from the camera, against a baseline kept on this device, and runs the load
 * model here: the production model fetched as JSON (backend/app/portable_model.py), or
 * the heuristic. Every function mirrors its server counterpart exactly, and
 * src/__tests__/onDevice.test.ts checks them against fixtures the server writes
 * (backend/scripts/make_on_device_fixture.py).
 *
 * Personalization runs here too. A per-learner calibration `a * score + b`, fitted to the
 * learner's own effort ratings and shrunk toward the shared one, stays on the device.
 * Learners who opt in send two clipped, noised numbers to improve the shared calibration.
 */
import type { LoadEstimate, WebcamFeature } from "./types";

export const WEBCAM_FEATURES = [
  "face_present", "gaze_on_screen", "gaze_dispersion", "blink_rate", "head_motion", "away_events",
] as const;
type WebcamName = (typeof WEBCAM_FEATURES)[number];
export type WebcamWindow = Record<WebcamName, number>;
export type Features = Record<string, number>;

const WINDOW_MS = 10_000;
export const SCALES: [string, number][] = [["", 10_000], ["_60s", 60_000], ["_180s", 180_000]];
export const LONGEST_MS = 180_000;
const EXTENSIVE = new Set<string>(["away_events"]);
export const BASELINE_SAMPLES = 18;
const MIN_BASELINE = 6;
const Z_CLIP = 5;
const FLOORS: Record<string, number> = {
  face_present: 0.05, gaze_on_screen: 0.05, gaze_dispersion: 0.02, blink_rate: 2.0, head_motion: 0.05,
};
const DEFAULT_FLOOR = 0.5;

export const WEBCAM_RAW = SCALES.flatMap(([sfx]) => WEBCAM_FEATURES.map((f) => f + sfx));
export const WEBCAM_COLUMNS = [...WEBCAM_RAW, ...WEBCAM_RAW.map((c) => "z_" + c)];

/**
 * Python's built-in sum() of floats (3.12+): Neumaier's compensated summation, as CPython
 * does it. Plain `+=` differs from the server in the last bit often enough to matter here.
 */
export function pySum(xs: Iterable<number>): number {
  let f = 0;
  let c = 0;
  for (const x of xs) {
    const t = f + x;
    if (Math.abs(f) >= Math.abs(x)) c += f - t + x;
    else c += x - t + f;
    f = t;
  }
  return c !== 0 && Number.isFinite(c) ? f + c : f;
}

/** Python's round(x, 4): correctly rounded, ties to even. */
export function round4(x: number): number {
  const [int, frac] = Math.abs(x).toFixed(100).split(".");
  if (frac[4] === "5" && /^0*$/.test(frac.slice(5))) {
    // An exact tie (toFixed would round it up): keep the even fourth digit.
    const down = `${int}.${frac.slice(0, 4)}`;
    const mag = Number(frac[3]) % 2 === 0 ? Number(down) : Number((Number(down) + 1e-4).toFixed(4));
    return x < 0 ? -mag : mag;
  }
  return Number(x.toFixed(4));
}

/** The webcam features over (end - window, end], as backend/app/features.py computes them. */
export function webcamWindow(rows: WebcamFeature[], endMs: number, windowMs: number): WebcamWindow {
  const inside = rows.filter((r) => endMs - windowMs <= r.ts_ms && r.ts_ms <= endMs).sort((a, b) => a.ts_ms - b.ts_ms);
  if (inside.length === 0) {
    return { face_present: 0, gaze_on_screen: 0, gaze_dispersion: 0, blink_rate: 0, head_motion: 0, away_events: 0 };
  }
  const n = inside.length;
  const sum = pySum;
  // Windows before blink calibration report 0, which isn't a measurement.
  const blinkRows = inside.filter((r) => r.calibrated !== false);
  return {
    face_present: sum(inside.map((r) => r.face_present)) / n,
    gaze_on_screen: sum(inside.map((r) => r.gaze_on_screen)) / n,
    gaze_dispersion: sum(inside.map((r) => r.gaze_dispersion)) / n,
    blink_rate: blinkRows.length ? sum(blinkRows.map((r) => r.blink_rate)) / blinkRows.length : 0,
    head_motion: sum(inside.map((r) => r.head_motion)) / n,
    away_events: sum(inside.map((r) => r.away_events)),
  };
}

type Stats = Record<string, [number, number]>;

/** Mean and sample sd of each feature over the baseline windows (backend Baseline.stats). */
export function baselineStats(baseline: WebcamWindow[]): Stats | null {
  const samples = baseline.slice(0, BASELINE_SAMPLES);
  if (samples.length < MIN_BASELINE) return null;
  const stats: Stats = {};
  for (const f of WEBCAM_FEATURES) {
    let xs = samples.map((s) => s[f] ?? 0);
    if (!EXTENSIVE.has(f)) xs = xs.filter((x) => x !== 0);
    if (xs.length < 2) {
      stats[f] = [xs.length ? xs[0] : 0, 0];
      continue;
    }
    const m = pySum(xs) / xs.length;
    stats[f] = [m, Math.sqrt(pySum(xs.map((x) => (x - m) ** 2)) / (xs.length - 1))];
  }
  return stats;
}

/** The webcam model columns at `t`: raw over every scale, and z against the baseline. */
export function webcamColumns(rows: WebcamFeature[], baseline: WebcamWindow[], t: number): Features {
  const out: Features = {};
  const stats = baselineStats(baseline);
  for (const [sfx, ms] of SCALES) {
    const w = webcamWindow(rows, t, ms);
    for (const f of WEBCAM_FEATURES) {
      const x = w[f];
      out[f + sfx] = x;
      let z = 0;
      if (stats && !(!EXTENSIVE.has(f) && x === 0)) {
        const [mean, sd] = stats[f];
        const rate = EXTENSIVE.has(f) ? (x * WINDOW_MS) / ms : x;
        z = round4(Math.max(-Z_CLIP, Math.min(Z_CLIP, (rate - mean) / Math.max(sd, FLOORS[f] ?? DEFAULT_FLOOR))));
      }
      out["z_" + f + sfx] = z;
    }
  }
  return out;
}

// --- the model -------------------------------------------------------------------------------

interface Tree { f: number[]; t: number[]; l: number[]; r: number[]; v: number[] }
export type PortableModel =
  | { kind: "boosting"; feature_names: string[]; base: number; rate: number; trees: Tree[] }
  | { kind: "forest"; feature_names: string[]; trees: Tree[] }
  | { kind: "linear"; feature_names: string[]; mean: number[]; scale: number[]; coef: number[]; intercept: number };

function treeValue(tree: Tree, x: number[]): number {
  let i = 0;
  // scikit-learn compares features as float32.
  while (tree.f[i] >= 0) i = Math.fround(x[tree.f[i]]) <= tree.t[i] ? tree.l[i] : tree.r[i];
  return tree.v[i];
}

/** The model's raw output (1-7 effort) for one feature dict; missing features are 0. */
export function predict(doc: PortableModel, features: Features): number {
  const x = doc.feature_names.map((n) => features[n] ?? 0);
  if (doc.kind === "boosting") return doc.base + doc.rate * pySum(doc.trees.map((t) => treeValue(t, x)));
  if (doc.kind === "forest") return pySum(doc.trees.map((t) => treeValue(t, x))) / doc.trees.length;
  return doc.intercept + pySum(x.map((xi, i) => (doc.coef[i] * (xi - doc.mean[i])) / (doc.scale[i] !== 0 ? doc.scale[i] : 1)));
}

export type Estimate = { score: number; confidence: number; label: string; action: string | null };

const labelOf = (s: number) => (s < 0.33 ? "LOW" : s < 0.66 ? "MED" : "HIGH");

function actionOf(label: string, f: Features): string | null {
  if (label === "HIGH" && (f.compile_errors ?? 0) + (f.wrong ?? 0) >= 2) return "DECOMPOSE_TASK";
  if (label === "HIGH" && (f.hint_open ?? 0) >= 2) return "WORKED_EXAMPLE";
  if (label === "LOW" && (f.correct ?? 0) >= 1) return "HARDER_NEXT";
  return null;
}

/** backend/app/features.py heuristic_load_score, term for term. */
export function heuristic(f: Features): Estimate {
  const g = (k: string) => f[k] ?? 0;
  let score = 0.0;
  score += 0.18 * Math.min(g("compile_errors"), 3);
  score += 0.12 * Math.min(g("runtime_errors"), 3);
  score += 0.20 * Math.min(g("wrong"), 3);
  score += 0.10 * Math.min(g("hint_open"), 4);
  score += 0.10 * Math.min(g("pause_mean_ms") / 1500.0, 2.0);
  score += 0.08 * Math.min(g("delete_ratio") / 0.25, 2.0);
  score += 0.10 * Math.min(g("away_events"), 3);
  score += 0.12 * Math.min(g("head_motion") / 1.0, 2.0);
  score -= 0.08 * Math.min(g("correct"), 3);
  score -= 0.10 * Math.min(g("gaze_on_screen"), 1.0);
  score -= 0.08 * Math.min(g("face_present"), 1.0);
  score = Math.max(0.0, Math.min(1.0, score / 1.2));
  const label = labelOf(score);
  let confidence = 0.55;
  if (g("face_present") > 0.2) confidence += 0.15;
  if (g("compile_errors") + g("wrong") + g("run_code") + g("hint_open") > 0) confidence += 0.15;
  confidence = Math.min(0.95, confidence);
  let action: string | null = null;
  if (label === "HIGH" && g("compile_errors") + g("wrong") >= 2) action = "DECOMPOSE_TASK";
  else if (label === "HIGH" && g("hint_open") >= 2) action = "WORKED_EXAMPLE";
  else if (label === "LOW" && g("correct") >= 1) action = "HARDER_NEXT";
  return { score, confidence, label, action };
}

/** backend/app/ml_inference.py estimate(): the model, or the heuristic when there is none. */
export function estimate(features: Features, model: PortableModel | null, cal: Calibration = IDENTITY): Estimate {
  if (!model) {
    // The heuristic's actions are actionOf's rules, so with no calibration this is heuristic() exactly.
    const h = heuristic(features);
    const score = calibrate(h.score, cal);
    const label = labelOf(score);
    return { ...h, score, label, action: actionOf(label, features) };
  }
  const raw = predict(model, features);
  const score = calibrate(Math.max(0, Math.min(1, (raw - 1) / 6)), cal);
  let confidence = 0.7;
  if ((features.face_present ?? 0) > 0.2) confidence += 0.1;
  if ((features.compile_errors ?? 0) + (features.wrong ?? 0) + (features.run_code ?? 0) > 0) confidence += 0.1;
  const label = labelOf(score);
  return { score, confidence: Math.min(0.95, confidence), label, action: actionOf(label, features) };
}

// --- calibration ------------------------------------------------------------------------------

export interface Calibration { slope: number; intercept: number }
export const IDENTITY: Calibration = { slope: 1, intercept: 0 };
export const MIN_PAIRS = 3; // ratings before a personal calibration is used or shared
const SHRINK = 2; // pull toward the shared calibration, in "ratings' worth"
export const CLIP = 0.5; // as backend/app/on_device.py
export const NOISE_SD = 0.1;

export interface Pair { score: number; effort: number } // both 0-1

export function calibrate(score: number, cal: Calibration): number {
  return Math.max(0, Math.min(1, cal.slope * score + cal.intercept));
}

/** Least squares of effort on score, shrunk toward `prior` (ridge on the difference). */
export function fitCalibration(pairs: Pair[], prior: Calibration = IDENTITY): Calibration {
  if (pairs.length < MIN_PAIRS) return prior;
  let ss = 0, s = 0, sy = 0, y = 0;
  for (const p of pairs) {
    ss += p.score * p.score;
    s += p.score;
    sy += p.score * p.effort;
    y += p.effort;
  }
  const n = pairs.length;
  // [ss+λ  s ] [a]   [sy + λ a0]
  // [s   n+λ ] [b] = [y  + λ b0]
  const a11 = ss + SHRINK, a12 = s, a22 = n + SHRINK;
  const r1 = sy + SHRINK * prior.slope, r2 = y + SHRINK * prior.intercept;
  const det = a11 * a22 - a12 * a12;
  const slope = (r1 * a22 - a12 * r2) / det;
  const intercept = (a11 * r2 - a12 * r1) / det;
  // A learner's ratings shouldn't flip or flatten the scale.
  return { slope: Math.max(0.25, Math.min(4, slope)), intercept: Math.max(-1, Math.min(1, intercept)) };
}

function gaussian(random: () => number): number {
  const u = 1 - random();
  const v = random();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

function secureRandom(): number {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return a[0] / 2 ** 32;
}

/** What an opted-in browser sends: the move from the shared calibration, clipped, plus noise. */
export function federatedUpdate(personal: Calibration, shared: Calibration, random: () => number = secureRandom) {
  let ds = personal.slope - shared.slope;
  let di = personal.intercept - shared.intercept;
  const norm = Math.hypot(ds, di);
  if (norm > CLIP) {
    ds *= CLIP / norm;
    di *= CLIP / norm;
  }
  return { d_slope: ds + NOISE_SD * gaussian(random), d_intercept: di + NOISE_SD * gaussian(random) };
}

// --- the engine the tutor uses ------------------------------------------------------------------

export interface Stored {
  baseline: WebcamWindow[];
  pairs: Record<string, Pair[]>; // by model version
  share: boolean;
}

export const emptyStore = (): Stored => ({ baseline: [], pairs: {}, share: false });

const storeKey = (userId: string) => `alt.onDevice.${userId}`;

export function loadStore(userId: string): Stored {
  try {
    const raw = localStorage.getItem(storeKey(userId));
    return raw ? { ...emptyStore(), ...JSON.parse(raw) } : emptyStore();
  } catch {
    return emptyStore();
  }
}

export function saveStore(userId: string, s: Stored): void {
  try {
    localStorage.setItem(storeKey(userId), JSON.stringify(s));
  } catch {}
}

export function forgetStore(userId: string): void {
  try {
    localStorage.removeItem(storeKey(userId));
  } catch {}
}

/**
 * Holds the camera's recent windows, the learner's baseline and their calibration pairs.
 * Nothing here is sent anywhere except `federatedUpdate`'s output, and only if `store.share`.
 */
export class OnDeviceEngine {
  private rows: WebcamFeature[] = [];
  private recent: { ts: number; score: number }[] = [];
  model: PortableModel | null = null;
  modelVersion = "heuristic";
  shared: Calibration = IDENTITY;

  constructor(public store: Stored) {}

  /** Whether the blurred calibration update may be shared. */
  setShare(share: boolean): void {
    this.store.share = share;
  }

  /** Forgets everything this device learned. */
  reset(store: Stored): void {
    this.store = store;
  }

  add(f: WebcamFeature): void {
    this.rows.push(f);
    const cutoff = f.ts_ms - LONGEST_MS - WINDOW_MS;
    while (this.rows.length && this.rows[0].ts_ms < cutoff) this.rows.shift();
  }

  /** Every 10 s while the learner is active: grow the baseline (first 3 active minutes). */
  sampleBaseline(now: number): boolean {
    if (this.store.baseline.length >= BASELINE_SAMPLES) return false;
    const w = webcamWindow(this.rows, now, WINDOW_MS);
    if (w.face_present === 0 && w.head_motion === 0 && w.away_events === 0) return false; // camera not running
    this.store.baseline.push(w);
    return true;
  }

  get pairs(): Pair[] {
    return this.store.pairs[this.modelVersion] ?? [];
  }

  get calibration(): Calibration {
    return fitCalibration(this.pairs, this.shared);
  }

  /** The estimate shown to the learner, from the server's telemetry features plus the camera. */
  estimate(serverFeatures: Features, now: number): Estimate {
    const f = { ...serverFeatures, ...webcamColumns(this.rows, this.store.baseline, now) };
    const raw = estimate(f, this.model);
    this.recent.push({ ts: now, score: raw.score });
    if (this.recent.length > 200) this.recent.shift();
    return estimate(f, this.model, this.calibration);
  }

  /** An effort rating (Paas 1-9) for the window before `promptedAt`. Returns whether a pair was added. */
  addRating(promptedAt: number, windowMs: number, rating: number): boolean {
    const inside = this.recent.filter((r) => promptedAt - windowMs <= r.ts && r.ts <= promptedAt);
    if (!inside.length) return false;
    const score = inside.reduce((s, r) => s + r.score, 0) / inside.length;
    const list = (this.store.pairs[this.modelVersion] ??= []);
    list.push({ score, effort: (rating - 1) / 8 });
    if (list.length > 50) list.shift();
    return true;
  }

  /** The update to share, or null when not opted in or too few ratings. */
  shareable(random?: () => number) {
    if (!this.store.share || this.pairs.length < MIN_PAIRS) return null;
    return { model_version: this.modelVersion, ...federatedUpdate(this.calibration, this.shared, random) };
  }

  toLoad(e: Estimate): LoadEstimate {
    return {
      load_score: e.score, label: e.label, confidence: e.confidence,
      recommended_action: e.action ?? undefined, model_version: this.modelVersion, on_device: true,
    };
  }
}
