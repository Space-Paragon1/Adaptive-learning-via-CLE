"use client";

import { useEffect, useState, type ReactNode } from "react";
import { errorMessage } from "../lib/api";
import {
  fetchConsentDocument,
  submitConsent,
  NO_CHOICES,
  type ConsentChoices,
  type ConsentDocument,
  type ConsentState,
} from "../lib/consent";
import { Banner, ChevronDownIcon, ScreenTitle } from "./ui";

interface Props {
  /** Starting choices, e.g. the participant's current consent. Defaults to all unchecked (opt-in). */
  initial?: ConsentChoices;
  submitLabel?: string;
  onSaved: (state: ConsentState) => void;
  /** Show the full study information beside the choices. */
  showDocument?: boolean;
  /**
   * "consent": the study information as a table beside the choices (first visit).
   * "privacy": the choices first, the information as sections that open, and ``belowChoices`` under them.
   */
  layout?: "consent" | "privacy";
  belowChoices?: ReactNode;
}

export default function ConsentForm({
  initial,
  submitLabel = "Save",
  onSaved,
  showDocument = true,
  layout = "consent",
  belowChoices,
}: Props) {
  const [doc, setDoc] = useState<ConsentDocument | null>(null);
  const [choices, setChoices] = useState<ConsentChoices>(initial ?? NO_CHOICES);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetchConsentDocument()
      .then((d) => {
        if (!cancelled) setDoc(d);
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!doc) {
    return <div className="text-dust">{error ?? "Loading consent information..."}</div>;
  }

  const requiredMet = doc.choices.filter((c) => c.required).every((c) => choices[c.key]);

  async function save(next: ConsentChoices) {
    if (!doc) return;
    setSaving(true);
    setError(null);
    try {
      onSaved(await submitConsent(doc.version, next));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSaving(false);
    }
  }

  const required = doc.choices.filter((c) => c.required);
  const optional = doc.choices.filter((c) => !c.required);
  const off = !choices.participate;

  const checkbox = (c: ConsentDocument["choices"][number]) => {
    // Optional data can't be collected from someone who isn't taking part.
    const disabled = !c.required && off;
    return (
      <label
        key={c.key}
        className={`flex min-h-[40px] items-start gap-3 text-body ${disabled ? "text-dust" : "text-chalk"}`}
      >
        <input
          type="checkbox"
          className="mt-0.5 h-5 w-5 shrink-0"
          checked={choices[c.key] && !disabled}
          disabled={disabled}
          onChange={(e) => setChoices({ ...choices, [c.key]: e.target.checked })}
        />
        <span>
          {c.label}
          {c.required ? <>{" "}<span className="ml-1 text-small text-dust">(required)</span></> : null}
        </span>
      </label>
    );
  };

  // The webcam choice as two equal options. "Share with the study" carries the consent text and
  // sets the same consent value as the old checkbox; "Keep on this device" (the default) shares nothing.
  const webcamChoice = (c: ConsentDocument["choices"][number]) => {
    const sharing = choices.webcam && !off;
    const card = (on: boolean) =>
      `flex min-w-0 items-start gap-3 rounded-inset border p-4 ${on && !off ? "border-butter" : "border-edge"} ${
        off ? "cursor-not-allowed" : "cursor-pointer"
      }`;
    return (
      <fieldset key={c.key} disabled={off} className="space-y-2">
        <legend className={`mb-2 text-small ${off ? "text-dust" : "text-chalk"}`}>Where webcam data goes</legend>
        <div className={`grid gap-2 ${layout === "privacy" ? "md:grid-cols-2" : ""}`}>
          <label className={card(!sharing)}>
            <input
              type="radio"
              name="consent-webcam"
              className="mt-1 h-[18px] w-[18px] shrink-0"
              checked={!sharing}
              onChange={() => setChoices({ ...choices, webcam: false })}
            />
            <span className="text-small">
              <span className={`block text-ui font-semibold ${off ? "text-dust" : "text-chalk"}`}>Keep on this device</span>
              <span className="sr-only">. </span>
              <span className="block text-dust">
                Your load estimate is worked out in this browser. Nothing from the camera is sent.
              </span>{" "}
              <span className="block text-dust">You can still switch the camera on or off later.</span>
            </span>
          </label>
          <label className={card(sharing)}>
            <input
              type="radio"
              name="consent-webcam"
              className="mt-1 h-[18px] w-[18px] shrink-0"
              checked={sharing}
              onChange={() => setChoices({ ...choices, webcam: true })}
            />
            <span className="text-small">
              <span className={`block text-ui font-semibold ${off ? "text-dust" : "text-chalk"}`}>Share with the study</span>
              <span className="sr-only">. </span>
              <span className="block text-dust">
                Numbers (blink rate, gaze, head movement) are sent for research. Never images or video.
              </span>{" "}
              <span className="block text-dust">{c.label}</span>
            </span>
          </label>
        </div>
      </fieldset>
    );
  };

  const form = (
    <form
      className="space-y-4 rounded-panel bg-surface p-6"
      aria-labelledby="choices-title"
      onSubmit={(e) => {
        e.preventDefault();
        // Optional choices only count for someone who takes part.
        save(choices.participate ? choices : { ...NO_CHOICES, age_confirmed: choices.age_confirmed });
      }}
    >
      <h2 id="choices-title" className="heading">
        Your choices
      </h2>
      <fieldset className="space-y-1">
        <legend className="sr-only">Required</legend>
        {required.map(checkbox)}
      </fieldset>
      {optional.length > 0 && (
        <fieldset className="space-y-3 border-t border-line pt-4">
          <legend className="sr-only">Optional</legend>
          <p className="text-small text-dust">
            {off ? "Optional. You can choose these once you agree to take part." : "Optional. The tutor works without these."}
          </p>
          {optional.map((c) => (c.key === "webcam" ? webcamChoice(c) : checkbox(c)))}
        </fieldset>
      )}

      {error && <Banner role="alert" tone="error" title={error} />}

      <div className="flex flex-wrap gap-3 pt-1">
        <button type="submit" disabled={!requiredMet || saving} className={requiredMet ? "btn-primary" : "btn-off"}>
          {saving ? "Saving..." : submitLabel}
        </button>
        <button type="button" disabled={saving} onClick={() => save(NO_CHOICES)} className="btn-secondary">
          I do not want to take part
        </button>
      </div>
      {!requiredMet && (
        <p className="text-small text-dust">{submitLabel} turns on when both required boxes are ticked.</p>
      )}
    </form>
  );

  const version = <p className="text-small text-dust">Consent document version {doc.version}</p>;

  if (layout === "privacy") {
    return (
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-10">
          {form}
          {belowChoices}
        </div>
        {showDocument && (
          <section aria-labelledby="collected-title">
            <h2 id="collected-title" className="heading mb-3 mt-3">
              What is collected
            </h2>
            {doc.sections.map((sec, i) => (
              <details key={sec.heading} open={i < 2} className="group border-t border-line">
                <summary className="flex min-h-[52px] cursor-pointer list-none items-center justify-between gap-3 font-head text-[17px] font-bold text-chalk">
                  {sec.heading}
                  <ChevronDownIcon className="text-chalk transition-transform group-open:rotate-180" />
                </summary>
                <p className="pb-4 text-ui text-chalk">{sec.body}</p>
              </details>
            ))}
            <div className="border-t border-line pt-4">{version}</div>
          </section>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {showDocument && <ScreenTitle>{doc.title}</ScreenTitle>}
      <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_420px]">
        {showDocument && (
          <div className="order-2 lg:order-1">
            {doc.sections.map((sec) => (
              <section key={sec.heading} className="grid gap-2 border-t border-line py-5 md:grid-cols-[220px_minmax(0,1fr)] md:gap-6">
                <h2 className="font-head text-[17px] font-bold text-chalk">{sec.heading}</h2>
                <p className="text-ui text-chalk">{sec.body}</p>
              </section>
            ))}
            {version}
          </div>
        )}
        <div className="order-1 lg:sticky lg:top-6 lg:order-2">
          {form}
          {belowChoices}
        </div>
      </div>
    </div>
  );
}
