"use client";

import { CameraIcon, CameraOffIcon, WarningIcon } from "./ui";

import { useEffect, useRef, useState } from "react";
import { FaceMeshProcessor } from "../lib/faceMeshProcessor";
import { errorMessage } from "../lib/api";
import { currentWebcamContext, webcamProblem, type WebcamProblem } from "../lib/webcamProblem";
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
  const [rawStatus, setStatus] = useState<"off" | "starting" | "on" | "problem">("off");
  const [problem, setProblem] = useState<WebcamProblem | null>(null);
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
          setProblem(webcamProblem(err, currentWebcamContext()));
          setStatus("problem");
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

  const failed = status === "problem" && problem !== null;
  const word = status === "on" ? "Active" : status === "starting" ? "Starting..." : failed ? problem.word : "Off";
  return (
    <div className="space-y-2">
      <div className={`flex items-center gap-2 text-ui font-semibold ${failed ? "text-error" : status === "on" ? "text-chalk" : "text-dust"}`}>
        {status === "on" ? <CameraIcon className="text-correct" /> : failed ? <WarningIcon /> : <CameraOffIcon />}
        <span>Webcam: {word}</span>
      </div>
      {failed && (
        <p role="alert" className="text-small text-chalk">
          {problem.text}
        </p>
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
