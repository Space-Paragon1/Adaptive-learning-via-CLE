/**
 * Webcam feature geometry: pure functions over MediaPipe Face Landmarker
 * output (478 normalized landmarks and a 4x4 facial transformation matrix).
 * Nothing here touches the camera, so it is unit-tested with synthetic faces.
 *
 * Every estimate is relative, not calibrated to the screen: "gaze on screen"
 * means the head faces the camera and the irises sit near the middle of the
 * eyes, which is what a learner looking at a laptop screen looks like.
 */
import type { WebcamFeature } from "./types";

export interface Point {
  x: number;
  y: number;
}

// Face Mesh indices. EAR points are p1..p6 in Soukupová & Čech (2016).
export const LEFT_EYE_EAR = [33, 160, 158, 133, 153, 144];
export const RIGHT_EYE_EAR = [362, 385, 387, 263, 373, 380];
export const LEFT_EYE = { cornerA: 33, cornerB: 133, upper: 159, lower: 145, iris: 468 };
export const RIGHT_EYE = { cornerA: 362, cornerB: 263, upper: 386, lower: 374, iris: 473 };
export const LANDMARK_COUNT = 478;

const dist = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);

/** Eye aspect ratio: eye height over width. ~0.25-0.35 open, near 0 closed. */
export function eyeAspectRatio(lm: Point[], idx: number[]): number {
  const [p1, p2, p3, p4, p5, p6] = idx.map((i) => lm[i]);
  const width = dist(p1, p4);
  if (width === 0) return 0;
  return (dist(p2, p6) + dist(p3, p5)) / (2 * width);
}

/** Mean EAR of both eyes. */
export function meanEAR(lm: Point[]): number {
  return (eyeAspectRatio(lm, LEFT_EYE_EAR) + eyeAspectRatio(lm, RIGHT_EYE_EAR)) / 2;
}

/**
 * Where the iris sits within one eye: x from one corner (0) to the other (1),
 * left to right in the image; y from the upper lid (0) to the lower lid (1).
 * About 0.5 each when looking straight ahead.
 */
export function irisPosition(lm: Point[], eye: typeof LEFT_EYE): Point {
  let a = lm[eye.cornerA];
  let b = lm[eye.cornerB];
  if (a.x > b.x) [a, b] = [b, a];
  const iris = lm[eye.iris];
  const ab = { x: b.x - a.x, y: b.y - a.y };
  const len2 = ab.x * ab.x + ab.y * ab.y;
  const x = len2 === 0 ? 0.5 : ((iris.x - a.x) * ab.x + (iris.y - a.y) * ab.y) / len2;
  const up = lm[eye.upper];
  const low = lm[eye.lower];
  const h = low.y - up.y;
  const y = h === 0 ? 0.5 : (iris.y - up.y) / h;
  return { x, y };
}

/** Mean iris position of both eyes. */
export function gazeRatio(lm: Point[]): Point {
  const l = irisPosition(lm, LEFT_EYE);
  const r = irisPosition(lm, RIGHT_EYE);
  return { x: (l.x + r.x) / 2, y: (l.y + r.y) / 2 };
}

/** 3x3 rotation (row-major) from a 4x4 matrix stored column-major, as MediaPipe returns it. */
export function rotationFromMatrix(data: ArrayLike<number>): number[] {
  const at = (r: number, c: number) => data[c * 4 + r];
  return [at(0, 0), at(0, 1), at(0, 2), at(1, 0), at(1, 1), at(1, 2), at(2, 0), at(2, 1), at(2, 2)];
}

/**
 * Head yaw and pitch in degrees from a rotation matrix: the direction the face
 * points (its +z axis). 0/0 faces the camera; yaw is left/right, pitch up/down.
 */
export function headAngles(rot: number[]): { yaw: number; pitch: number } {
  const fx = rot[2];
  const fy = rot[5];
  const fz = rot[8];
  const deg = 180 / Math.PI;
  return { yaw: Math.atan2(fx, fz) * deg, pitch: Math.atan2(fy, Math.hypot(fx, fz)) * deg };
}

/** Angle in radians between two rotations: how far the head turned. */
export function rotationDelta(a: number[], b: number[]): number {
  // trace(Aᵀ B)
  let tr = 0;
  for (let i = 0; i < 3; i++) for (let k = 0; k < 3; k++) tr += a[k * 3 + i] * b[k * 3 + i];
  return Math.acos(Math.max(-1, Math.min(1, (tr - 1) / 2)));
}

/**
 * Blink detection with a per-person baseline. EAR varies a lot between people
 * and camera angles, so a fixed threshold misses blinks for some and
 * over-counts for others. The baseline is the open-eye EAR, learned from the
 * first frames and then tracked slowly while the eyes are open.
 */
export class BlinkDetector {
  static CALIBRATION_FRAMES = 30;
  static CLOSE_RATIO = 0.65;
  static OPEN_RATIO = 0.8;
  static MIN_BLINK_MS = 40;
  static MAX_BLINK_MS = 500;

  private samples: number[] = [];
  baseline: number | null = null;
  private closedAt: number | null = null;

  get calibrated() {
    return this.baseline !== null;
  }

  /** Feed one frame. Returns true when a blink just ended. */
  update(ear: number, t: number): boolean {
    if (this.baseline === null) {
      this.samples.push(ear);
      if (this.samples.length >= BlinkDetector.CALIBRATION_FRAMES) {
        const sorted = [...this.samples].sort((a, b) => a - b);
        // The upper part of the distribution: blinks during calibration pull the median down.
        this.baseline = sorted[Math.floor(sorted.length * 0.7)];
        this.samples = [];
      }
      return false;
    }
    if (this.closedAt === null) {
      if (ear < this.baseline * BlinkDetector.CLOSE_RATIO) {
        this.closedAt = t;
      } else if (ear > this.baseline * BlinkDetector.OPEN_RATIO) {
        this.baseline = 0.98 * this.baseline + 0.02 * ear;
      }
      return false;
    }
    if (ear > this.baseline * BlinkDetector.OPEN_RATIO) {
      const d = t - this.closedAt;
      this.closedAt = null;
      // Shorter is noise; longer is eyes closed or looking down, not a blink.
      return d >= BlinkDetector.MIN_BLINK_MS && d <= BlinkDetector.MAX_BLINK_MS;
    }
    return false;
  }

  /** The face was lost: an eye closure in progress can't be completed. */
  reset() {
    this.closedAt = null;
  }
}

/** One processed video frame. `face` is null when no face was found. */
export interface FaceFrame {
  t: number;
  face: null | {
    ear: number;
    gaze: Point;
    /** Row-major 3x3 head rotation, or null if the model gave none. */
    rotation: number[] | null;
  };
}

export const ON_SCREEN = { maxYaw: 25, maxPitch: 20, irisMin: 0.3, irisMax: 0.7 };
/** Looking away for at least this long counts as one away event. */
export const AWAY_MS = 1000;
const BLINK_WINDOW_MS = 60_000;

/** Is a face looking at the screen? (See the note at the top of this file.) */
export function lookingAtScreen(face: NonNullable<FaceFrame["face"]>): boolean {
  if (face.gaze.x < ON_SCREEN.irisMin || face.gaze.x > ON_SCREEN.irisMax) return false;
  if (!face.rotation) return true;
  const { yaw, pitch } = headAngles(face.rotation);
  return Math.abs(yaw) <= ON_SCREEN.maxYaw && Math.abs(pitch) <= ON_SCREEN.maxPitch;
}

/** A gaze point combining head direction and iris offset, for dispersion. */
function gazePoint(face: NonNullable<FaceFrame["face"]>): Point {
  const { yaw, pitch } = face.rotation ? headAngles(face.rotation) : { yaw: 0, pitch: 0 };
  return { x: yaw / 30 + (face.gaze.x - 0.5) * 2, y: pitch / 30 + (face.gaze.y - 0.5) * 2 };
}

/**
 * Accumulates frames and emits one WebcamFeature per window (a few seconds).
 * Blink rate uses a rolling minute, since a few seconds hold too few blinks.
 */
export class WebcamWindow {
  private blink = new BlinkDetector();
  private blinks: number[] = [];
  private calibratedAt: number | null = null;

  private frames = 0;
  private faceFrames = 0;
  private onScreenFrames = 0;
  private gaze: Point[] = [];
  private angularSpeeds: number[] = [];
  private awayEvents = 0;
  private windowStart: number | null = null;

  private prev: { t: number; rotation: number[] } | null = null;
  private awaySince: number | null = null;
  private awayCounted = false;

  add(frame: FaceFrame) {
    if (this.windowStart === null) this.windowStart = frame.t;
    this.frames++;
    const face = frame.face;
    const attending = face !== null && lookingAtScreen(face);

    if (face) {
      this.faceFrames++;
      if (this.blink.update(face.ear, frame.t)) this.blinks.push(frame.t);
      if (this.blink.calibrated && this.calibratedAt === null) this.calibratedAt = frame.t;
      this.gaze.push(gazePoint(face));
      if (attending) this.onScreenFrames++;
      if (face.rotation) {
        // Only between close frames: a gap would turn a slow turn into a jump.
        if (this.prev && frame.t - this.prev.t > 0 && frame.t - this.prev.t <= 500) {
          this.angularSpeeds.push(rotationDelta(this.prev.rotation, face.rotation) / ((frame.t - this.prev.t) / 1000));
        }
        this.prev = { t: frame.t, rotation: face.rotation };
      }
    } else {
      this.blink.reset();
      this.prev = null;
    }

    if (attending) {
      this.awaySince = null;
      this.awayCounted = false;
    } else {
      if (this.awaySince === null) this.awaySince = frame.t;
      if (!this.awayCounted && frame.t - this.awaySince >= AWAY_MS) {
        this.awayEvents++;
        this.awayCounted = true;
      }
    }
  }

  /** The features for the frames since the last emit, then start a new window. */
  emit(now: number): WebcamFeature | null {
    if (this.frames === 0 || this.windowStart === null) return null;
    const elapsedS = Math.max((now - this.windowStart) / 1000, 1e-3);

    let dispersion = 0;
    if (this.gaze.length > 1) {
      const mx = this.gaze.reduce((s, p) => s + p.x, 0) / this.gaze.length;
      const my = this.gaze.reduce((s, p) => s + p.y, 0) / this.gaze.length;
      dispersion = Math.sqrt(this.gaze.reduce((s, p) => s + (p.x - mx) ** 2 + (p.y - my) ** 2, 0) / this.gaze.length);
    }

    this.blinks = this.blinks.filter((t) => now - t < BLINK_WINDOW_MS);
    let blinkRate = 0;
    if (this.calibratedAt !== null) {
      const spanMs = Math.min(BLINK_WINDOW_MS, now - this.calibratedAt);
      // Too short a span makes one blink look like a very high rate.
      blinkRate = spanMs >= 10_000 ? (this.blinks.length / spanMs) * 60_000 : 0;
    }

    const f: WebcamFeature = {
      ts_ms: now,
      face_present: this.faceFrames / this.frames,
      gaze_on_screen: this.onScreenFrames / this.frames,
      gaze_dispersion: dispersion,
      blink_rate: blinkRate,
      head_motion: this.angularSpeeds.length
        ? this.angularSpeeds.reduce((a, b) => a + b, 0) / this.angularSpeeds.length
        : 0,
      away_events: this.awayEvents,
      frames: this.frames,
      fps: this.frames / elapsedS,
      calibrated: this.blink.calibrated,
    };

    this.frames = this.faceFrames = this.onScreenFrames = this.awayEvents = 0;
    this.gaze = [];
    this.angularSpeeds = [];
    this.windowStart = now;
    return f;
  }
}
