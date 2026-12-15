import { useCallback, useEffect, useState } from "react";
import { getJSON, postJSON } from "./api";

export interface ConsentDocument {
  version: string;
  title: string;
  sections: { heading: string; body: string }[];
  choices: { key: ConsentKey; label: string; required: boolean }[];
}

export type ConsentKey = "age_confirmed" | "participate" | "telemetry" | "webcam" | "share_data";
export type ConsentChoices = Record<ConsentKey, boolean>;

export interface ConsentRecord extends ConsentChoices {
  consent_version: string;
  created_at: string;
}

export interface ConsentState {
  current_version: string;
  needs_consent: boolean;
  consent: ConsentRecord | null;
}

export const NO_CHOICES: ConsentChoices = { age_confirmed: false, participate: false, telemetry: false, webcam: false, share_data: false };

export function fetchConsentDocument(): Promise<ConsentDocument> {
  return getJSON("/consent/document");
}

export function submitConsent(version: string, choices: ConsentChoices): Promise<ConsentState> {
  return postJSON("/me/consent", { consent_version: version, ...choices });
}

/** The logged-in user's consent state, with a way to refresh it after a change. */
export function useConsentState(enabled: boolean) {
  const [state, setState] = useState<ConsentState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setState(await getJSON("/me/consent"));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    getJSON("/me/consent")
      .then((s: ConsentState) => {
        if (!cancelled) setState(s);
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [enabled]);

  return { state, error, refresh, setState };
}
