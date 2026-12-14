import { useCallback, useEffect, useState } from "react";
import { getJSON, postJSON } from "./api";

/** Where the learner is in the study flow (backend/app/study.py). */
export type StudyStage =
  | "pretest" | "learning" | "tlx" | "posttest" | "sus" | "retention_wait" | "retention" | "done";
export type TestStep = "pretest" | "posttest" | "retention";

export interface StudyState {
  enabled: boolean;
  stage: StudyStage | null;
  learning_minutes?: number;
  learning_ends_at_ms?: number | null;
  retention_opens_at_ms?: number | null;
  server_now_ms?: number;
}

export interface AssessmentItem {
  id: string;
  prompt: string;
  code: string;
  choices: string[];
}

export interface Assessment {
  step: TestStep;
  items: AssessmentItem[];
}

export interface SusForm {
  items: string[];
  scale: { min: number; max: number; min_label: string; max_label: string };
}

export interface TlxItem {
  id: string;
  label: string;
  question: string;
  low: string;
  high: string;
}

export const fetchTlx = (): Promise<{ items: TlxItem[] }> => getJSON("/study/tlx");
export const submitTlx = (answers: Record<string, number>): Promise<StudyState> =>
  postJSON("/study/tlx", { answers });
export const fetchAssessment = (): Promise<Assessment> => getJSON("/study/assessment");
export const submitAssessment = (step: TestStep, answers: Record<string, number>): Promise<StudyState> =>
  postJSON("/study/assessment", { step, answers });
export const fetchSus = (): Promise<SusForm> => getJSON("/study/sus");
export const submitSus = (answers: number[]): Promise<StudyState> => postJSON("/study/sus", { answers });
export const finishLearning = (): Promise<StudyState> => postJSON("/study/learning/finish", {});

/**
 * Milliseconds until a server-time deadline, as seen now on this device.
 * `serverNowMs` was the server clock when the state was fetched at `fetchedAtMs`
 * (device clock), so device clock skew cancels out.
 */
export function msUntil(deadlineMs: number, serverNowMs: number, fetchedAtMs: number, deviceNowMs: number): number {
  const serverNowEstimate = serverNowMs + (deviceNowMs - fetchedAtMs);
  return Math.max(0, deadlineMs - serverNowEstimate);
}

/** "12:05" for a duration; hours when longer than one. */
export function formatRemaining(ms: number): string {
  const total = Math.ceil(ms / 1000);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mmss = `${String(m).padStart(h ? 2 : 1, "0")}:${String(s).padStart(2, "0")}`;
  return h ? `${h}:${mmss}` : mmss;
}

/** The logged-in learner's study state, with the device time it was fetched. */
export function useStudyState(enabled: boolean) {
  const [state, setStateRaw] = useState<StudyState | null>(null);
  const [fetchedAt, setFetchedAt] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const setState = useCallback((s: StudyState) => {
    setStateRaw(s);
    setFetchedAt(Date.now());
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    getJSON("/study/state")
      .then((s: StudyState) => {
        if (!cancelled) setState(s);
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [enabled, setState]);

  return { state, fetchedAt, error, setState };
}
