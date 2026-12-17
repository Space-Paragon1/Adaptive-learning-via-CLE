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
  const card = (on: boolean, disabled = false) =>
    `flex min-w-0 items-start gap-3 rounded-inset border p-4 ${on ? "border-butter" : "border-edge"} ${
      disabled ? "cursor-not-allowed" : "cursor-pointer"
    }`;
  return (
    <section aria-labelledby="webcam-title" className="side-section space-y-4">
      <div className="flex items-center justify-between">
        <h2 id="webcam-title" className="heading">
          Webcam
        </h2>
        <label className="flex min-h-[44px] cursor-pointer items-center gap-2 text-ui text-chalk">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => onEnabledChange(e.target.checked)}
            className="h-5 w-5"
          />
          Enable
        </label>
      </div>

      <WebcamFeatures enabled={enabled} onFeatures={onFeatures} local={effective === "device"} />

      <fieldset className="space-y-2">
        <legend className="mb-2 text-small text-chalk">Where webcam data goes</legend>
        <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-1">
          <label className={card(effective === "device")}>
            <input
              type="radio"
              name="webcam-mode"
              className="mt-1 h-[18px] w-[18px] shrink-0"
              checked={effective === "device"}
              onChange={() => onModeChange("device")}
            />
            <span className="text-small">
              <span className="block text-ui font-semibold text-chalk">Keep on this device</span>
              <span className="block text-dust">
                Your load estimate is worked out in this browser. Nothing from the camera is sent.
              </span>
            </span>
          </label>
          <label className={card(effective === "study", !studyAllowed)}>
            <input
              type="radio"
              name="webcam-mode"
              className="mt-1 h-[18px] w-[18px] shrink-0"
              disabled={!studyAllowed}
              checked={effective === "study"}
              onChange={() => onModeChange("study")}
            />
            <span className="text-small">
              <span className="block text-ui font-semibold text-chalk">Share with the study</span>
              <span className="block text-dust">
                Numbers (blink rate, gaze, head movement) are sent for research. Never images or video.
              </span>
              {!studyAllowed && (
                <span className="mt-1 block text-chalk">Turn on webcam consent under Privacy &amp; data first.</span>
              )}
            </span>
          </label>
        </div>
      </fieldset>

      {enabled && effective === "device" && (
        <div className="space-y-3 border-t border-line pt-4 text-small text-dust" data-testid="on-device-status">
          <p>
            {device.baseline < BASELINE_SAMPLES
              ? `Learning your usual look: ${device.baseline}/${BASELINE_SAMPLES} active moments.`
              : "Your usual look is learned (kept on this device)."}{" "}
            {device.ratings >= MIN_PAIRS
              ? `Personalized from ${device.ratings} effort ratings.`
              : `Personalized after ${MIN_PAIRS} effort ratings (${device.ratings} so far).`}
          </p>
          <label className="flex cursor-pointer items-start gap-3 text-chalk">
            <input
              type="checkbox"
              className="mt-0.5 h-5 w-5 shrink-0"
              checked={device.share}
              onChange={(e) => onShareChange(e.target.checked)}
            />
            <span>
              Help improve the estimate for everyone
              <span className="block text-dust">
                Sends two blurred numbers about how your ratings differ from the estimate. Nothing else.
              </span>
            </span>
          </label>
          <button type="button" onClick={onForget} className="btn-text -ml-2">
            Forget what this device learned
          </button>
        </div>
      )}
    </section>
  );
}
