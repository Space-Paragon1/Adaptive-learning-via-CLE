"use client";

import { useEffect, useState } from "react";
import { errorMessage } from "../lib/api";
import {
  fetchAssessment,
  fetchSus,
  fetchTlx,
  submitAssessment,
  submitSus,
  submitTlx,
  type Assessment,
  type StudyState,
  type SusForm,
  type TlxItem,
} from "../lib/study";
import { Banner } from "./ui";

const TEST_INTRO: Record<string, { title: string; body: string }> = {
  pretest: {
    title: "Before you start: a short quiz",
    body:
      "Twelve questions about what short pieces of JavaScript print. Work them out in your head, without running " +
      "the code. It's fine not to know an answer: pick your best guess. You won't be told your score.",
  },
  posttest: {
    title: "One more quiz",
    body:
      "Twelve questions like the ones at the start, with different code. Work them out in your head, as before.",
  },
  retention: {
    title: "Follow-up quiz",
    body: "A last set of twelve questions, to see what you remember. Work them out in your head, as before.",
  },
};

function Card({ children }: { children: React.ReactNode }) {
  return <div className="space-y-5 rounded-panel bg-surface p-6">{children}</div>;
}

function AssessmentForm({ onDone }: { onDone: (s: StudyState) => void }) {
  const [test, setTest] = useState<Assessment | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchAssessment().then(setTest).catch((e) => setError(errorMessage(e)));
  }, []);

  if (error && !test) return <Banner role="alert" tone="error" title={`Could not load the quiz: ${error}`} />;
  if (!test) return <p className="text-dust">Loading...</p>;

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
        <h1 className="font-head text-display font-bold text-chalk">{intro.title}</h1>
        <p className="mt-2 max-w-[68ch] text-body text-chalk">{intro.body}</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {test.items.map((item, i) => (
          <fieldset key={item.id} className="flex flex-col rounded-panel bg-surface p-5">
            <legend className="sr-only">Question {i + 1}</legend>
            <p className="mb-2 text-small text-dust" aria-hidden>
              Question {i + 1} of {test.items.length}
            </p>
            <p className="font-head text-[17px] font-bold text-chalk">{item.prompt}</p>
            <pre className="mt-3 flex-1 overflow-x-auto rounded-inset bg-code-bg p-4 font-mono text-small text-code-text">
              <code>{item.code}</code>
            </pre>
            <div className="mt-3 grid grid-cols-2 gap-2">
              {item.choices.map((choice, c) => (
                <label
                  key={c}
                  className={`flex min-h-[44px] cursor-pointer items-center gap-3 rounded-control border px-3 text-chalk hover:bg-ledge ${
                    answers[item.id] === c ? "border-butter" : "border-edge"
                  }`}
                >
                  <input
                    type="radio"
                    name={item.id}
                    value={c}
                    checked={answers[item.id] === c}
                    onChange={() => setAnswers((a) => ({ ...a, [item.id]: c }))}
                    className="h-[18px] w-[18px] shrink-0"
                  />
                  <span className="break-all font-mono text-small">{choice}</span>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      {error && <Banner role="alert" tone="error" title={error} />}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-5">
        <button type="submit" disabled={!complete || saving} className={complete ? "btn-primary" : "btn-off"}>
          {saving ? "Saving..." : "Submit answers"}
        </button>
        <span className="text-small text-chalk">
          {Object.keys(answers).length} of {test.items.length} answered
        </span>
        {!complete && <span className="text-small text-dust">Answer every question to continue.</span>}
      </div>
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

  if (error && !form) return <Banner role="alert" tone="error" title={`Could not load the survey: ${error}`} />;
  if (!form) return <p className="text-dust">Loading...</p>;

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
        <h1 className="font-head text-display font-bold text-chalk">How was the tutor to use?</h1>
        <p className="mt-2 max-w-[68ch] text-body text-chalk">
          Ten statements about the tutor. For each, choose from 1 ({form.scale.min_label.toLowerCase()}) to 5 (
          {form.scale.max_label.toLowerCase()}). Go with your first reaction.
        </p>
      </div>
      <Card>
        {form.items.map((statement, i) => (
          <fieldset key={i} className="space-y-2">
            <legend className="text-body text-chalk">
              {i + 1}. {statement}
            </legend>
            <div className="flex flex-wrap items-center gap-3 text-small text-dust">
              <span className="w-28 text-right max-sm:hidden" aria-hidden>{form.scale.min_label}</span>
              {values.map((v) => (
                <label key={v} className="flex min-h-[44px] min-w-[32px] cursor-pointer flex-col items-center justify-center gap-1 text-chalk">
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
                    className="h-[18px] w-[18px]"
                  />
                  {v}
                </label>
              ))}
              <span className="w-28 max-sm:hidden" aria-hidden>{form.scale.max_label}</span>
            </div>
          </fieldset>
        ))}
      </Card>
      {error && <Banner role="alert" tone="error" title={error} />}
      <button
        type="submit"
        disabled={!complete || saving}
        className={complete ? "btn-primary" : "btn-off"}
      >
        {saving ? "Saving..." : "Submit"}
      </button>
    </form>
  );
}

/** Raw NASA-TLX about the learning phase: six 0-100 sliders, each moved at least once. */
function TlxSurvey({ onDone }: { onDone: (s: StudyState) => void }) {
  const [items, setItems] = useState<TlxItem[] | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchTlx().then((t) => setItems(t.items)).catch((e) => setError(errorMessage(e)));
  }, []);

  if (error && !items) return <Banner role="alert" tone="error" title={`Could not load the questions: ${error}`} />;
  if (!items) return <p className="text-dust">Loading...</p>;
  const complete = items.every((item) => answers[item.id] !== undefined);

  return (
    <form
      className="space-y-6"
      onSubmit={async (e) => {
        e.preventDefault();
        setSaving(true);
        try {
          onDone(await submitTlx(answers));
        } catch (err) {
          setError(errorMessage(err));
          setSaving(false);
        }
      }}
    >
      <div>
        <h1 className="font-head text-display font-bold text-chalk">How demanding was the learning phase?</h1>
        <p className="mt-2 max-w-[68ch] text-body text-chalk">
          Think about the problems you just worked on. Move each slider to where it fits; every slider needs an answer.
        </p>
      </div>
      <Card>
        {items.map((item) => {
          const v = answers[item.id];
          return (
            <div key={item.id} className="space-y-1">
              <label htmlFor={`tlx-${item.id}`} className="block text-body text-chalk">
                <span className="font-semibold">{item.label}.</span> {item.question}
              </label>
              <div className="flex items-center gap-3 text-caption text-dust">
                <span className="w-16 text-right" aria-hidden>{item.low}</span>
                <input
                  id={`tlx-${item.id}`}
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={v ?? 50}
                  aria-valuetext={v === undefined ? "Not answered" : `${v} of 100 (${item.low} to ${item.high})`}
                  onChange={(e) => setAnswers((a) => ({ ...a, [item.id]: Number(e.target.value) }))}
                  onClick={(e) => {
                    // Clicking the thumb where it already sits still counts as an answer.
                    const value = Number((e.target as HTMLInputElement).value);
                    setAnswers((a) => ({ ...a, [item.id]: value }));
                  }}
                  className="min-h-[44px] flex-1"
                />
                <span className="w-16" aria-hidden>{item.high}</span>
                <span className="w-8 font-mono text-chalk">{v ?? "–"}</span>
              </div>
            </div>
          );
        })}
      </Card>
      {error && <Banner role="alert" tone="error" title={error} />}
      <button
        type="submit"
        disabled={!complete || saving}
        className={complete ? "btn-primary" : "btn-off"}
      >
        {saving ? "Saving..." : "Continue"}
      </button>
      {!complete && <p className="text-small text-dust">Answer every question to continue.</p>}
    </form>
  );
}

const STEPS: { stage: StudyState["stage"]; label: string }[] = [
  { stage: "pretest", label: "First quiz" },
  { stage: "learning", label: "Learning phase" },
  { stage: "tlx", label: "How demanding it was" },
  { stage: "posttest", label: "Second quiz" },
  { stage: "sus", label: "How the tutor was to use" },
];

/** Where the participant is in the study: numbered steps, the current one in yellow. */
export function StudySteps({ stage }: { stage: StudyState["stage"] }) {
  const later = stage === "retention_wait" || stage === "retention" || stage === "done";
  const steps = later ? [...STEPS, { stage: "retention" as const, label: "Follow-up quiz" }] : STEPS;
  const current = stage === "retention_wait" ? -1 : steps.findIndex((st) => st.stage === stage);
  const doneUpTo = stage === "done" ? steps.length : current === -1 ? STEPS.length : current;
  return (
    <nav aria-label="Study steps" className="border-b border-line bg-surface">
      <ol className="mx-auto flex max-w-[1240px] flex-wrap gap-x-6 gap-y-2 px-4 py-3 md:px-8">
        {steps.map((st, i) => {
          const on = i === current;
          return (
            <li key={st.label} aria-current={on ? "step" : undefined} className="flex items-center gap-2 text-small">
              <span
                aria-hidden="true"
                className={`flex h-6 w-6 items-center justify-center rounded-full border text-caption ${
                  on ? "border-butter bg-butter font-semibold text-butter-ink" : i < doneUpTo ? "border-correct text-correct" : "border-dust text-dust"
                }`}
              >
                {i + 1}
              </span>
              <span className={on ? "font-semibold text-chalk" : "text-dust"}>
                {st.label}
                {i < doneUpTo && !on ? <span className="sr-only"> (done)</span> : null}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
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
    case "tlx":
      return <TlxSurvey onDone={onChange} />;
    case "sus":
      return <SusSurvey onDone={onChange} />;
    case "retention_wait":
      return (
        <Card>
          <h1 className="font-head text-display font-bold text-chalk">Thank you! One step left, later</h1>
          <p className="text-body text-chalk">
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
          <h1 className="font-head text-display font-bold text-chalk">You&apos;ve finished the study. Thank you!</h1>
          <p className="text-body text-chalk">
            Your answers have been saved. You can download or delete your data at any time under Privacy &amp; data.
          </p>
        </Card>
      );
    default:
      return null;
  }
}
