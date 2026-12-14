"use client";

import { useEffect, useState } from "react";
import { errorMessage } from "../lib/api";
import {
  fetchAssessment,
  fetchSus,
  submitAssessment,
  submitSus,
  type Assessment,
  type StudyState,
  type SusForm,
} from "../lib/study";

const TEST_INTRO: Record<string, { title: string; body: string }> = {
  pretest: {
    title: "Before you start: a short quiz",
    body:
      "Six questions about what short pieces of JavaScript print. Work them out in your head, without running " +
      "the code. It's fine not to know an answer: pick your best guess. You won't be told your score.",
  },
  posttest: {
    title: "Learning phase done: one more quiz",
    body:
      "Six questions like the ones at the start, with different code. Work them out in your head, as before.",
  },
  retention: {
    title: "Follow-up quiz",
    body: "A last set of six questions, to see what you remember. Work them out in your head, as before.",
  },
};

function Card({ children }: { children: React.ReactNode }) {
  return <div className="bg-slate-800 rounded-xl p-6 border border-slate-700 space-y-5">{children}</div>;
}

function AssessmentForm({ onDone }: { onDone: (s: StudyState) => void }) {
  const [test, setTest] = useState<Assessment | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchAssessment().then(setTest).catch((e) => setError(errorMessage(e)));
  }, []);

  if (error && !test) return <p className="text-red-400">Could not load the quiz: {error}</p>;
  if (!test) return <p className="text-gray-400">Loading...</p>;

  const intro = TEST_INTRO[test.step];
  const complete = test.items.every((item) => answers[item.id] !== undefined);

  return (
    <form
      className="space-y-6"
      onSubmit={async (e) => {
        e.preventDefault();
        setSaving(true);
        try {
          onDone(await submitAssessment(test.step, answers));
        } catch (err) {
          setError(errorMessage(err));
          setSaving(false);
        }
      }}
    >
      <div>
        <h1 className="text-2xl font-bold text-white">{intro.title}</h1>
        <p className="text-gray-300 mt-2">{intro.body}</p>
      </div>
      {test.items.map((item, i) => (
        <fieldset key={item.id} className="bg-slate-800 rounded-xl p-5 border border-slate-700">
          <legend className="sr-only">Question {i + 1}</legend>
          <p className="text-sm text-gray-400 mb-2" aria-hidden>
            Question {i + 1} of {test.items.length}
          </p>
          <p className="text-white font-medium">{item.prompt}</p>
          <pre className="mt-3 p-3 bg-slate-950 rounded-lg text-sm text-gray-200 overflow-x-auto">
            <code>{item.code}</code>
          </pre>
          <div className="mt-3 grid grid-cols-2 gap-2">
            {item.choices.map((choice, c) => (
              <label
                key={c}
                className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-700/60 hover:bg-slate-700 cursor-pointer text-gray-100"
              >
                <input
                  type="radio"
                  name={item.id}
                  value={c}
                  checked={answers[item.id] === c}
                  onChange={() => setAnswers((a) => ({ ...a, [item.id]: c }))}
                  className="accent-blue-500"
                />
                <span className="font-mono">{choice}</span>
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      {error && <p className="text-red-400" role="alert">{error}</p>}
      <button
        type="submit"
        disabled={!complete || saving}
        className="px-5 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg font-medium"
      >
        {saving ? "Saving..." : "Submit answers"}
      </button>
      {!complete && <p className="text-sm text-gray-400">Answer every question to continue.</p>}
    </form>
  );
}

function SusSurvey({ onDone }: { onDone: (s: StudyState) => void }) {
  const [form, setForm] = useState<SusForm | null>(null);
  const [answers, setAnswers] = useState<(number | undefined)[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchSus().then(setForm).catch((e) => setError(errorMessage(e)));
  }, []);

  if (error && !form) return <p className="text-red-400">Could not load the survey: {error}</p>;
  if (!form) return <p className="text-gray-400">Loading...</p>;

  const values = Array.from({ length: form.scale.max - form.scale.min + 1 }, (_, i) => form.scale.min + i);
  const complete = form.items.every((_, i) => answers[i] !== undefined);

  return (
    <form
      className="space-y-6"
      onSubmit={async (e) => {
        e.preventDefault();
        setSaving(true);
        try {
          onDone(await submitSus(answers as number[]));
        } catch (err) {
          setError(errorMessage(err));
          setSaving(false);
        }
      }}
    >
      <div>
        <h1 className="text-2xl font-bold text-white">How was the tutor to use?</h1>
        <p className="text-gray-300 mt-2">
          Ten statements about the tutor. For each, choose from 1 ({form.scale.min_label.toLowerCase()}) to 5 (
          {form.scale.max_label.toLowerCase()}). Go with your first reaction.
        </p>
      </div>
      <Card>
        {form.items.map((statement, i) => (
          <fieldset key={i} className="space-y-2">
            <legend className="text-gray-100">
              {i + 1}. {statement}
            </legend>
            <div className="flex items-center gap-3 text-sm text-gray-400">
              <span className="w-28 text-right" aria-hidden>{form.scale.min_label}</span>
              {values.map((v) => (
                <label key={v} className="flex flex-col items-center gap-1 cursor-pointer text-gray-200">
                  <input
                    type="radio"
                    name={`sus-${i}`}
                    value={v}
                    checked={answers[i] === v}
                    onChange={() =>
                      setAnswers((a) => {
                        const next = [...a];
                        next[i] = v;
                        return next;
                      })
                    }
                    aria-label={`${v}${v === form.scale.min ? ` (${form.scale.min_label})` : ""}${
                      v === form.scale.max ? ` (${form.scale.max_label})` : ""
                    }`}
                    className="accent-blue-500"
                  />
                  {v}
                </label>
              ))}
              <span className="w-28" aria-hidden>{form.scale.max_label}</span>
            </div>
          </fieldset>
        ))}
      </Card>
      {error && <p className="text-red-400" role="alert">{error}</p>}
      <button
        type="submit"
        disabled={!complete || saving}
        className="px-5 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg font-medium"
      >
        {saving ? "Saving..." : "Submit"}
      </button>
    </form>
  );
}

/** The study screens shown instead of the tutor outside the learning phase. */
export default function StudyFlow({ state, onChange }: { state: StudyState; onChange: (s: StudyState) => void }) {
  switch (state.stage) {
    case "pretest":
    case "posttest":
    case "retention":
      // Keyed by step so each test starts with a fresh form.
      return <AssessmentForm key={state.stage} onDone={onChange} />;
    case "sus":
      return <SusSurvey onDone={onChange} />;
    case "retention_wait":
      return (
        <Card>
          <h1 className="text-2xl font-bold text-white">Thank you! One step left, later</h1>
          <p className="text-gray-300">
            There&apos;s a short follow-up quiz
            {state.retention_opens_at_ms
              ? ` from ${new Date(state.retention_opens_at_ms).toLocaleDateString()}`
              : " in a few days"}
            . Log in again then to take it.
          </p>
        </Card>
      );
    case "done":
      return (
        <Card>
          <h1 className="text-2xl font-bold text-white">You&apos;ve finished the study. Thank you!</h1>
          <p className="text-gray-300">
            Your answers have been saved. You can download or delete your data at any time under Privacy &amp; data.
          </p>
        </Card>
      );
    default:
      return null;
  }
}
