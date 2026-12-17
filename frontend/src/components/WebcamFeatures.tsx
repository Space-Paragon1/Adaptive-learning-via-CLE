"use client";

import { CameraIcon, CameraOffIcon, WarningIcon } from "./ui";

import { useEffect, useRef, useState } from "react";
import { FaceMeshProcessor } from "../lib/faceMeshProcessor";
import { errorMessage } from "../lib/api";
import type { WebcamFeature } from "../lib/types";

export default function WebcamFeatures({
  enabled,
  onFeatures,
  local = false,
}: {
  enabled: boolean;
  onFeatures: (f: WebcamFeature) => void;
  /** On-device mode: nothing from the camera leaves the browser. */
  local?: boolean;
}) {
  const [rawStatus, setStatus] = useState<"off" | "starting" | "on" | "blocked" | "unavailable">("off");
  const status = enabled ? rawStatus : "off";
  const videoRef = useRef<HTMLVideoElement>(null);
  const processorRef = useRef<FaceMeshProcessor | null>(null);

  useEffect(() => {
    if (!enabled) {
      if (processorRef.current) {
        processorRef.current.stop();
        processorRef.current = null;
      }
      return;
    }

    let cancelled = false;

    async function start() {
      if (!videoRef.current) return;
      setStatus("starting");

      try {
        const processor = new FaceMeshProcessor(videoRef.current, onFeatures);
        await processor.initialize();
        if (cancelled) {
          processor.stop();
          return;
        }
        processorRef.current = processor;
        setStatus("on");
      } catch (err) {
        if (!cancelled) {
          // Camera permission errors are DOMExceptions; anything else means the model didn't load.
          const denied = err instanceof DOMException && (err.name === "NotAllowedError" || err.name === "NotFoundError");
          setStatus(denied ? "blocked" : "unavailable");
          console.warn("Webcam features unavailable:", errorMessage(err));
        }
      }
    }

    start();

    return () => {
      cancelled = true;
      if (processorRef.current) {
        processorRef.current.stop();
        processorRef.current = null;
      }
    };
  }, [enabled, onFeatures]);

  const word =
    status === "on"
      ? "Active"
      : status === "starting"
        ? "Starting..."
        : status === "blocked"
          ? "Permission denied"
          : status === "unavailable"
            ? "Face tracking unavailable"
            : "Off";
  const problem = status === "blocked" || status === "unavailable";
  return (
    <div className="space-y-2">
      <div className={`flex items-center gap-2 text-ui font-semibold ${problem ? "text-error" : status === "on" ? "text-chalk" : "text-dust"}`}>
        {status === "on" ? <CameraIcon className="text-correct" /> : problem ? <WarningIcon /> : <CameraOffIcon />}
        <span>Webcam: {word}</span>
      </div>
      {status === "blocked" && (
        <p className="text-small text-chalk">
          Your browser blocked the camera. Allow it in the address bar, then tick Enable again. The tutor works without it.
        </p>
      )}
      {status === "unavailable" && (
        <p className="text-small text-chalk">Face tracking could not start on this device. The tutor works without it.</p>
      )}
      {status === "on" && (
        <p className="text-small text-dust">
          {local
            ? "Face tracking runs in your browser, and nothing from the camera leaves it."
            : "Face tracking runs in your browser. Only numbers (blink rate, gaze, head movement) are sent; no images or video are stored or transmitted."}
        </p>
      )}
      {/* A self-view while the camera is on, so it is never on unnoticed. Rendered (not display:none) so frames decode. */}
      <video
        ref={videoRef}
        className={status === "on" ? "w-40 rounded-inset -scale-x-100" : "pointer-events-none absolute h-px w-px opacity-0"}
        playsInline
        muted
        aria-label="Webcam preview"
      />
    </div>
  );
}
