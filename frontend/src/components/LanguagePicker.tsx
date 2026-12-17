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
    <fieldset className="flex flex-wrap items-center gap-x-5 text-small">
      <legend className="sr-only">Programming language</legend>
      <span aria-hidden="true" className="text-dust">
        Language
      </span>
      {LANGUAGES.map((l) => (
        <label
          key={l.value}
          className={`flex min-h-[44px] cursor-pointer items-center gap-2 ${
            value === l.value ? "font-semibold text-chalk" : "text-chalk"
          }`}
        >
          <input
            type="radio"
            name="language"
            value={l.value}
            checked={value === l.value}
            onChange={() => onChange(l.value)}
            className="h-[18px] w-[18px]"
          />
          {l.label}
        </label>
      ))}
    </fieldset>
  );
}
