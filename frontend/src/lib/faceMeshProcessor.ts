import type { FaceLandmarker } from "@mediapipe/tasks-vision";
import { LANDMARK_COUNT, WebcamWindow, gazeRatio, meanEAR, rotationFromMatrix, type FaceFrame } from "./faceGeometry";
import type { WebcamFeature } from "./types";
import { FaceModelError } from "./webcamProblem";

/** Served from public/ by scripts/fetch-face-model.mjs: no third-party requests at runtime. */
const WASM_BASE = "/mediapipe/wasm";
const MODEL_PATH = "/mediapipe/face_landmarker.task";
const TARGET_FPS = 15;
const EMIT_EVERY_MS = 2000;

type OnFeatures = (f: WebcamFeature) => void;

let landmarkerPromise: Promise<FaceLandmarker> | null = null;

/** Load the model once per page; later sessions reuse it. */
function loadLandmarker(): Promise<FaceLandmarker> {
  landmarkerPromise ??= (async () => {
    const { FaceLandmarker, FilesetResolver } = await import("@mediapipe/tasks-vision");
    const fileset = await FilesetResolver.forVisionTasks(WASM_BASE);
    const options = (delegate: "GPU" | "CPU") => ({
      baseOptions: { modelAssetPath: MODEL_PATH, delegate },
      runningMode: "VIDEO" as const,
      numFaces: 1,
      outputFacialTransformationMatrixes: true,
    });
    try {
      return await FaceLandmarker.createFromOptions(fileset, options("GPU"));
    } catch {
      return await FaceLandmarker.createFromOptions(fileset, options("CPU"));
    }
  })();
  const p = landmarkerPromise;
  p.catch(() => {
    if (landmarkerPromise === p) landmarkerPromise = null; // allow a retry
  });
  return p.catch((err) => {
    throw new FaceModelError(err);
  });
}

/**
 * Runs the Face Landmarker on the webcam in the browser and reports numeric
 * features every few seconds. Frames never leave this object: no image,
 * landmark or video data is stored or sent.
 */
export class FaceMeshProcessor {
  private stream: MediaStream | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private running = false;
  private window = new WebcamWindow();
  private lastVideoTime = -1;
  private lastEmit = 0;

  constructor(
    private videoEl: HTMLVideoElement,
    private onFeatures: OnFeatures,
  ) {}

  async initialize(): Promise<void> {
    // No camera API outside https/localhost: say so before downloading anything.
    if (!navigator.mediaDevices?.getUserMedia) throw new DOMException("camera API unavailable", "SecurityError");
    // Load the model first: if it fails, the camera never turns on.
    const landmarker = await loadLandmarker();
    this.stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 640, height: 480, facingMode: "user" },
      audio: false,
    });
    this.videoEl.srcObject = this.stream;
    await this.videoEl.play();
    this.running = true;
    this.lastEmit = performance.now();
    this.loop(landmarker);
  }

  private loop(landmarker: FaceLandmarker) {
    if (!this.running) return;
    const started = performance.now();
    const v = this.videoEl;
    if (v.readyState >= 2 && v.currentTime !== this.lastVideoTime) {
      this.lastVideoTime = v.currentTime;
      const result = landmarker.detectForVideo(v, started);
      this.window.add(toFrame(Date.now(), result));
    }
    if (started - this.lastEmit >= EMIT_EVERY_MS) {
      const f = this.window.emit(Date.now());
      if (f) this.onFeatures(f);
      this.lastEmit = started;
    }
    // A timer, not requestAnimationFrame: rAF stops in background tabs, and a
    // capped rate keeps CPU use down on slow laptops.
    const spent = performance.now() - started;
    this.timer = setTimeout(() => this.loop(landmarker), Math.max(0, 1000 / TARGET_FPS - spent));
  }

  stop() {
    this.running = false;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.videoEl.srcObject = null;
  }
}

function toFrame(t: number, result: ReturnType<FaceLandmarker["detectForVideo"]>): FaceFrame {
  const lm = result.faceLandmarks[0];
  if (!lm || lm.length < LANDMARK_COUNT) return { t, face: null };
  const m = result.facialTransformationMatrixes?.[0];
  return {
    t,
    face: {
      ear: meanEAR(lm),
      gaze: gazeRatio(lm),
      rotation: m ? rotationFromMatrix(m.data) : null,
    },
  };
}
