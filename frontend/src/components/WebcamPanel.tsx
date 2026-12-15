"use client";

import WebcamFeatures from "./WebcamFeatures";
import { BASELINE_SAMPLES, MIN_PAIRS } from "../lib/onDevice";
import type { WebcamFeature } from "../lib/types";

/** "device": the camera's features stay in this browser. "study": they are sent to the study. */
export type WebcamMode = "device" | "study";

const KEY = "alt.webcamMode";

/** The learner's saved choice; without one, share only if they consented to webcam data for the study. */
export function loadWebcamMode(studyConsent: boolean): WebcamMode {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "study" || saved === "device") return saved;
  } catch {}
  return studyConsent ? "study" : "device";
}

export function saveWebcamMode(m: WebcamMode): void {
  try {
    localStorage.setItem(KEY, m);
  } catch {}
}

export interface DeviceInfo {
  baseline: number;
  ratings: number;
  share: boolean;
}

export default function WebcamPanel({
  enabled, onEnabledChange, mode, onModeChange, studyAllowed, onFeatures, device, onShareChange, onForget,
}: {
  enabled: boolean;
  onEnabledChange: (on: boolean) => void;
  mode: WebcamMode;
  onModeChange: (m: WebcamMode) => void;
  /** Whether the learner consented to sharing webcam features with the study. */
  studyAllowed: boolean;
  onFeatures: (f: WebcamFeature) => void;
  device: DeviceInfo;
  onShareChange: (share: boolean) => void;
  onForget: () => void;
}) {
  const effective: WebcamMode = studyAllowed ? mode : "device";
  return (
    <div className="bg-slate-800 rounded-xl p-5 border border-slate-700 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold text-gray-400 uppercase">Webcam</h3>
        <label className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => onEnabledChange(e.target.checked)}
            className="accent-blue-500"
          />
          Enable
        </label>
      </div>

      <fieldset className="space-y-1 text-sm text-gray-300">
        <legend className="sr-only">Where webcam data goes</legend>
        <label className="flex items-start gap-2 cursor-pointer">
          <input
            type="radio"
            name="webcam-mode"
            className="mt-1 accent-blue-500"
            checked={effective === "device"}
            onChange={() => onModeChange("device")}
          />
          <span>
            Keep on this device
            <span className="block text-xs text-gray-400">
              Your load estimate is worked out in this browser. Nothing from the camera is sent.
            </span>
          </span>
        </label>
        <label
          className={`flex items-start gap-2 ${studyAllowed ? "cursor-pointer" : "opacity-60"}`}
          title={studyAllowed ? undefined : "Turn on webcam consent under Privacy & data first"}
        >
          <input
            type="radio"
            name="webcam-mode"
            className="mt-1 accent-blue-500"
            disabled={!studyAllowed}
            checked={effective === "study"}
            onChange={() => onModeChange("study")}
          />
          <span>
            Share with the study
            <span className="block text-xs text-gray-400">
              Numbers (blink rate, gaze, head movement) are sent for research. Never images or video.
            </span>
          </span>
        </label>
      </fieldset>

      <WebcamFeatures enabled={enabled} onFeatures={onFeatures} local={effective === "device"} />

      {enabled && effective === "device" && (
        <div className="text-xs text-gray-400 space-y-2 border-t border-slate-700 pt-3" data-testid="on-device-status">
          <p>
            {device.baseline < BASELINE_SAMPLES
              ? `Learning your usual look: ${device.baseline}/${BASELINE_SAMPLES} active moments.`
              : "Your usual look is learned (kept on this device)."}{" "}
            {device.ratings >= MIN_PAIRS
              ? `Personalized from ${device.ratings} effort ratings.`
              : `Personalized after ${MIN_PAIRS} effort ratings (${device.ratings} so far).`}
          </p>
          <label className="flex items-start gap-2 text-gray-300 cursor-pointer">
            <input
              type="checkbox"
              className="mt-0.5 accent-blue-500"
              checked={device.share}
              onChange={(e) => onShareChange(e.target.checked)}
            />
            <span>
              Help improve the estimate for everyone
              <span className="block text-gray-400">
                Sends two blurred numbers about how your ratings differ from the estimate. Nothing else.
              </span>
            </span>
          </label>
          <button type="button" onClick={onForget} className="underline hover:text-gray-200">
            Forget what this device learned
          </button>
        </div>
      )}
    </div>
  );
}
