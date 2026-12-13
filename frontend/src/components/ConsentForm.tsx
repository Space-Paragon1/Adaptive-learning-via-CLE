"use client";

import { useEffect, useState } from "react";
import { errorMessage } from "../lib/api";
import {
  fetchConsentDocument,
  submitConsent,
  NO_CHOICES,
  type ConsentChoices,
  type ConsentDocument,
  type ConsentState,
} from "../lib/consent";

interface Props {
  /** Starting choices, e.g. the participant's current consent. Defaults to all unchecked (opt-in). */
  initial?: ConsentChoices;
  submitLabel?: string;
  onSaved: (state: ConsentState) => void;
  /** Show the full study information above the choices. */
  showDocument?: boolean;
}

export default function ConsentForm({ initial, submitLabel = "Save", onSaved, showDocument = true }: Props) {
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
    return <div className="text-gray-400">{error ?? "Loading consent information..."}</div>;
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

  return (
    <div className="space-y-6">
      {showDocument && (
        <div className="space-y-4">
          <h1 className="text-2xl font-bold text-white">{doc.title}</h1>
          {doc.sections.map((s) => (
            <section key={s.heading}>
              <h2 className="text-base font-semibold text-white">{s.heading}</h2>
              <p className="mt-1 text-sm text-gray-300 leading-relaxed">{s.body}</p>
            </section>
          ))}
          <p className="text-xs text-gray-500">Consent document version {doc.version}</p>
        </div>
      )}

      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          // Optional choices only count for someone who takes part.
          save(choices.participate ? choices : { ...NO_CHOICES, age_confirmed: choices.age_confirmed });
        }}
      >
        <fieldset className="space-y-3">
          <legend className="sr-only">Your choices</legend>
          {doc.choices.map((c) => {
            // Optional data can't be collected from someone who isn't taking part.
            const disabled = !c.required && !choices.participate;
            return (
              <label key={c.key} className={`flex items-start gap-3 text-sm ${disabled ? "text-gray-500" : "text-gray-200"}`}>
                <input
                  type="checkbox"
                  className="mt-0.5 accent-blue-500"
                  checked={choices[c.key] && !disabled}
                  disabled={disabled}
                  onChange={(e) => setChoices({ ...choices, [c.key]: e.target.checked })}
                />
                <span>
                  {c.label}
                  {c.required ? <span className="ml-1 text-xs text-gray-500">(required)</span> : null}
                </span>
              </label>
            );
          })}
        </fieldset>

        {error && <p className="text-sm text-red-400" role="alert">{error}</p>}

        <div className="flex gap-3 pt-2">
          <button
            type="submit"
            disabled={!requiredMet || saving}
            className="px-5 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg font-medium transition"
          >
            {saving ? "Saving..." : submitLabel}
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => save(NO_CHOICES)}
            className="px-5 py-2 bg-slate-700 hover:bg-slate-600 disabled:opacity-50 text-white rounded-lg font-medium transition"
          >
            I do not want to take part
          </button>
        </div>
      </form>
    </div>
  );
}
