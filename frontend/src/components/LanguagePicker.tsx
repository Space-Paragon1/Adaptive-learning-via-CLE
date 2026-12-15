"use client";

import type { Language } from "../lib/types";

const KEY = "alt.language";
export const LANGUAGES: { value: Language; label: string }[] = [
  { value: "javascript", label: "JavaScript" },
  { value: "python", label: "Python" },
];

export function loadLanguage(): Language {
  try {
    return window.localStorage.getItem(KEY) === "python" ? "python" : "javascript";
  } catch {
    return "javascript";
  }
}

export function saveLanguage(l: Language) {
  try {
    window.localStorage.setItem(KEY, l);
  } catch {}
}

/** Which language the learner practises in: problems are listed and chosen in it. */
export default function LanguagePicker({ value, onChange }: { value: Language; onChange: (l: Language) => void }) {
  return (
    <fieldset className="mb-3 flex items-center gap-1 text-sm">
      <legend className="sr-only">Programming language</legend>
      <span aria-hidden="true" className="mr-2 text-xs text-gray-400">Language</span>
      {LANGUAGES.map((l) => (
        <label
          key={l.value}
          className={`cursor-pointer rounded-md border px-3 py-1 focus-within:outline focus-within:outline-blue-500 ${
            value === l.value
              ? "border-blue-500 bg-blue-600/20 text-blue-200"
              : "border-slate-600 text-gray-300 hover:text-white"
          }`}
        >
          <input
            type="radio"
            name="language"
            value={l.value}
            checked={value === l.value}
            onChange={() => onChange(l.value)}
            className="sr-only"
          />
          {l.label}
        </label>
      ))}
    </fieldset>
  );
}
