import {
  AWAY_MS,
  BlinkDetector,
  LANDMARK_COUNT,
  LEFT_EYE,
  LEFT_EYE_EAR,
  RIGHT_EYE,
  RIGHT_EYE_EAR,
  WebcamWindow,
  eyeAspectRatio,
  gazeRatio,
  headAngles,
  irisPosition,
  meanEAR,
  rotationDelta,
  rotationFromMatrix,
  type FaceFrame,
  type Point,
} from '../lib/faceGeometry';

/** A face whose eyes have the given EAR and irises sit at (ix, iy) within each eye. */
function face(ear = 0.3, ix = 0.5, iy = 0.5): Point[] {
  const lm: Point[] = Array.from({ length: LANDMARK_COUNT }, () => ({ x: 0, y: 0 }));
  const eye = (cx: number, ear6: number[], e: typeof LEFT_EYE) => {
    const w = 0.06;
    const h = ear * w; // EAR = (h + h) / (2w)
    const [p1, p2, p3, p4, p5, p6] = ear6;
    lm[p1] = { x: cx - w / 2, y: 0.4 };
    lm[p4] = { x: cx + w / 2, y: 0.4 };
    lm[p2] = { x: cx - w / 6, y: 0.4 - h / 2 };
    lm[p3] = { x: cx + w / 6, y: 0.4 - h / 2 };
    lm[p6] = { x: cx - w / 6, y: 0.4 + h / 2 };
    lm[p5] = { x: cx + w / 6, y: 0.4 + h / 2 };
    lm[e.upper] = { x: cx, y: 0.39 };
    lm[e.lower] = { x: cx, y: 0.41 };
    lm[e.iris] = { x: cx - w / 2 + ix * w, y: 0.39 + iy * 0.02 };
  };
  eye(0.4, LEFT_EYE_EAR, LEFT_EYE);
  eye(0.6, RIGHT_EYE_EAR, RIGHT_EYE);
  return lm;
}

/** Column-major 4x4 for a rotation of `deg` about the y axis (a head turn). */
function yawMatrix(deg: number): number[] {
  const a = (deg * Math.PI) / 180;
  const c = Math.cos(a), s = Math.sin(a);
  // rows: [c 0 s 0] [0 1 0 0] [-s 0 c 0] [0 0 0 1]
  return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
}

function pitchMatrix(deg: number): number[] {
  const a = (deg * Math.PI) / 180;
  const c = Math.cos(a), s = Math.sin(a);
  // rotation about x, chosen so positive = face tilted up (+y)
  // rows: [1 0 0 0] [0 c s 0] [0 -s c 0] [0 0 0 1]
  return [1, 0, 0, 0, 0, c, -s, 0, 0, s, c, 0, 0, 0, 0, 1];
}

describe('eye geometry', () => {
  it('computes EAR', () => {
    expect(eyeAspectRatio(face(0.3), LEFT_EYE_EAR)).toBeCloseTo(0.3);
    expect(meanEAR(face(0.05))).toBeCloseTo(0.05);
  });

  it('locates the iris within the eye', () => {
    const p = irisPosition(face(0.3, 0.8, 0.25), LEFT_EYE);
    expect(p.x).toBeCloseTo(0.8);
    expect(p.y).toBeCloseTo(0.25);
    expect(gazeRatio(face()).x).toBeCloseTo(0.5);
  });
});

describe('head pose', () => {
  it('reads yaw and pitch from a column-major matrix', () => {
    expect(headAngles(rotationFromMatrix(yawMatrix(0)))).toEqual({ yaw: 0, pitch: 0 });
    expect(headAngles(rotationFromMatrix(yawMatrix(30))).yaw).toBeCloseTo(30);
    expect(headAngles(rotationFromMatrix(yawMatrix(-40))).yaw).toBeCloseTo(-40);
    expect(headAngles(rotationFromMatrix(pitchMatrix(15))).pitch).toBeCloseTo(15);
  });

  it('measures the angle between two poses', () => {
    const a = rotationFromMatrix(yawMatrix(10));
    const b = rotationFromMatrix(yawMatrix(25));
    expect(rotationDelta(a, b)).toBeCloseTo((15 * Math.PI) / 180);
    expect(rotationDelta(a, a)).toBeCloseTo(0);
  });
});

describe('BlinkDetector', () => {
  function calibrated(ear = 0.3) {
    const d = new BlinkDetector();
    for (let i = 0; i < BlinkDetector.CALIBRATION_FRAMES; i++) d.update(ear, i * 66);
    return d;
  }

  it('learns a per-person baseline', () => {
    const d = calibrated(0.22);
    expect(d.calibrated).toBe(true);
    expect(d.baseline).toBeCloseTo(0.22);
  });

  it('counts a normal blink, relative to the baseline', () => {
    // Someone with narrow eyes: 0.15 would be "closed" for a fixed 0.2 threshold.
    const d = calibrated(0.18);
    expect(d.update(0.17, 10_000)).toBe(false);
    expect(d.update(0.08, 10_066)).toBe(false);
    expect(d.update(0.17, 10_200)).toBe(true);
  });

  it('ignores long closures and single-frame noise', () => {
    const d = calibrated();
    d.update(0.05, 10_000);
    expect(d.update(0.3, 11_500)).toBe(false); // 1.5 s: eyes closed, not a blink
    d.update(0.05, 20_000);
    expect(d.update(0.3, 20_010)).toBe(false); // 10 ms: noise
  });
});

describe('WebcamWindow', () => {
  const looking = (t: number, ear = 0.3, rotation = rotationFromMatrix(yawMatrix(0))): FaceFrame => ({
    t,
    face: { ear, gaze: gazeRatio(face()), rotation },
  });

  it('reports presence and on-screen gaze per frame', () => {
    const w = new WebcamWindow();
    for (let i = 0; i < 10; i++) w.add(looking(i * 100));
    for (let i = 10; i < 15; i++) w.add({ t: i * 100, face: { ear: 0.3, gaze: { x: 0.9, y: 0.5 }, rotation: null } });
    for (let i = 15; i < 20; i++) w.add({ t: i * 100, face: null });
    const f = w.emit(2_000)!;
    expect(f.frames).toBe(20);
    expect(f.face_present).toBeCloseTo(0.75);
    expect(f.gaze_on_screen).toBeCloseTo(0.5);
    expect(f.fps).toBeCloseTo(10);
  });

  it('counts an away event only after looking away long enough', () => {
    const w = new WebcamWindow();
    w.add(looking(0));
    // A glance away shorter than AWAY_MS is not an event.
    w.add({ t: 100, face: null });
    w.add(looking(100 + AWAY_MS - 200));
    // A long look away is one event, however many frames it spans.
    for (let t = 2_000; t <= 2_000 + 3 * AWAY_MS; t += 100) {
      w.add({ t, face: { ear: 0.3, gaze: gazeRatio(face()), rotation: rotationFromMatrix(yawMatrix(60)) } });
    }
    expect(w.emit(6_000)!.away_events).toBe(1);
  });

  it('measures head motion as angular speed', () => {
    const w = new WebcamWindow();
    // 30 degrees over one second, in 10 steps.
    for (let i = 0; i <= 10; i++) w.add(looking(i * 100, 0.3, rotationFromMatrix(yawMatrix(i * 3))));
    expect(w.emit(1_000)!.head_motion).toBeCloseTo((30 * Math.PI) / 180, 3);
  });

  it('reports a blink rate once calibrated over enough time', () => {
    const w = new WebcamWindow();
    let t = 0;
    for (let i = 0; i < BlinkDetector.CALIBRATION_FRAMES; i++) w.add(looking((t += 66)));
    expect(w.emit(t)!.calibrated).toBe(true);
    // 20 s at 15 fps with a blink at 4, 8, 12 and 16 s: 4 blinks -> 12 per minute.
    const start = t;
    while (t < start + 20_000) {
      t += 66;
      const sinceStart = t - start;
      const closing = sinceStart % 4_000 < 130 && sinceStart > 1_000;
      w.add(looking(t, closing ? 0.05 : 0.3));
    }
    expect(w.emit(t)!.blink_rate).toBeCloseTo(12, 0);
  });

  it('emits nothing without frames', () => {
    expect(new WebcamWindow().emit(1_000)).toBeNull();
  });
});
