/** Why the webcam didn't start, in words a learner can act on. */

/** Thrown when the face-tracking files (wasm runtime or model) fail to load. */
export class FaceModelError extends Error {
  constructor(cause: unknown) {
    super(`face model failed to load: ${cause instanceof Error ? cause.message : String(cause)}`);
    this.name = "FaceModelError";
  }
}

export type WebcamProblemKind = "insecure" | "blocked" | "no_camera" | "in_use" | "model" | "other";

export interface WebcamProblem {
  kind: WebcamProblemKind;
  /** Short status after "Webcam:". */
  word: string;
  /** What happened and what to do. */
  text: string;
}

export interface WebcamContext {
  /** window.isSecureContext: browsers only give camera access on https or localhost. */
  secure: boolean;
  /** The page's origin, e.g. http://192.168.4.150:3000. */
  origin: string;
  mac: boolean;
  dev: boolean;
}

const AGAIN = "then tick Enable again. The tutor works without it.";

export function webcamProblem(err: unknown, ctx: WebcamContext): WebcamProblem {
  if (!ctx.secure) {
    let local = "localhost";
    try {
      const u = new URL(ctx.origin);
      local = `http://localhost${u.port ? `:${u.port}` : ""}`;
    } catch {
      // keep the plain word
    }
    return {
      kind: "insecure",
      word: "Not available at this address",
      text: `Browsers only allow the camera on https sites or on localhost, and this page is open at ${ctx.origin}. Open it at ${local}, ${AGAIN}`,
    };
  }
  if (err instanceof FaceModelError) {
    return {
      kind: "model",
      word: "Face tracking unavailable",
      text: ctx.dev
        ? `The face-tracking files didn't load. Restart the frontend (npm run dev) so it can fetch them, reload the page, ${AGAIN}`
        : `The face-tracking files didn't load. Reload the page, ${AGAIN}`,
    };
  }
  const name = err instanceof DOMException || err instanceof Error ? err.name : "";
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    const mac = ctx.mac ? " On a Mac, also switch your browser on in System Settings → Privacy & Security → Camera, and reopen the browser." : "";
    return {
      kind: "blocked",
      word: "Permission denied",
      text: `The camera is blocked. Allow it from the camera icon in the address bar.${mac} Reload the page, ${AGAIN}`,
    };
  }
  if (name === "NotFoundError" || name === "OverconstrainedError" || name === "DevicesNotFoundError") {
    return {
      kind: "no_camera",
      word: "No camera found",
      text: `No camera was found. Connect one or check that it's turned on, ${AGAIN}`,
    };
  }
  if (name === "NotReadableError" || name === "TrackStartError" || name === "AbortError") {
    return {
      kind: "in_use",
      word: "Camera in use",
      text: `The camera couldn't start. Another app may be using it (for example Zoom, Teams or FaceTime). Close that app, ${AGAIN}`,
    };
  }
  return {
    kind: "other",
    word: "Face tracking unavailable",
    text: `Face tracking could not start on this device. Reload the page and try again. The tutor works without it.`,
  };
}

export function currentWebcamContext(): WebcamContext {
  return {
    secure: typeof window === "undefined" ? true : window.isSecureContext,
    origin: typeof window === "undefined" ? "" : window.location.origin,
    mac: typeof navigator !== "undefined" && /Mac/i.test(navigator.userAgent),
    dev: process.env.NODE_ENV === "development",
  };
}
