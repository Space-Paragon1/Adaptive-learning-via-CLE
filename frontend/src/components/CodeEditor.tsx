"use client";

import { useEffect, useRef } from "react";
import { Compartment, EditorState } from "@codemirror/state";
import {
  EditorView,
  drawSelection,
  highlightActiveLine,
  highlightActiveLineGutter,
  keymap,
  lineNumbers,
} from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { bracketMatching, indentOnInput } from "@codemirror/language";
import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";
import { linter, lintGutter } from "@codemirror/lint";
import type { KeystrokeSummary } from "../lib/eventSchema";
import { summarizeKeystrokes } from "../lib/telemetrySignals";
import { editStats, syntaxDiagnostics } from "../lib/editorDiagnostics";
import { accessibleOneDark } from "../lib/editorTheme";

interface CodeEditorProps {
  value: string;
  onChange: (value: string) => void;
  onKeystrokeMetrics: (metrics: KeystrokeSummary) => void;
  /** Syntax highlighting and syntax-error markers follow the item's language. */
  language?: "javascript" | "python";
}

const languageSupport = (l: "javascript" | "python") => (l === "python" ? python() : javascript());

/**
 * CodeMirror 6 with JavaScript highlighting and inline syntax-error markers.
 *
 * Deliberately left out: auto-closing brackets and autocompletion. Both change
 * what the learner types, and so the keystroke signals the load model reads,
 * and they are help the study doesn't control.
 *
 * Typing is summarised every 2 s for telemetry (characters typed and deleted,
 * inter-key intervals). Text the app sets (a new problem, a faded starter) is
 * not counted: only transactions that come from the user are.
 *
 * Keyboard: Tab indents, so it can't also move focus. Esc then Tab (within 2 s)
 * leaves the editor, and Ctrl+M (Shift+Alt+M on macOS) toggles Tab between
 * indenting and moving focus. Both are CodeMirror built-ins; the hint below the
 * editor says so and is linked to it with aria-describedby.
 */
export const EDITOR_HINT_ID = "code-editor-keyboard-hint";

export default function CodeEditor({ value, onChange, onKeystrokeMetrics, language = "javascript" }: CodeEditorProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const languageConf = useRef(new Compartment());
  const initialLanguage = useRef(language);
  const viewRef = useRef<EditorView | null>(null);
  const onChangeRef = useRef(onChange);
  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  const keystrokeTimes = useRef<number[]>([]);
  const deletesRef = useRef(0);
  const charsRef = useRef(0);
  // Last edit of the previous batch, so intervals across batches are counted.
  const lastBatchTsRef = useRef<number | null>(null);

  useEffect(() => {
    if (!hostRef.current) return;
    const view = new EditorView({
      parent: hostRef.current,
      state: EditorState.create({
        doc: value,
        extensions: [
          lineNumbers(),
          highlightActiveLineGutter(),
          highlightActiveLine(),
          drawSelection(),
          history(),
          indentOnInput(),
          bracketMatching(),
          keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
          languageConf.current.of(languageSupport(initialLanguage.current)),
          linter((v) => syntaxDiagnostics(v.state), { delay: 600 }),
          lintGutter(),
          accessibleOneDark,
          EditorView.contentAttributes.of({
            "aria-label": "Code editor",
            "aria-describedby": EDITOR_HINT_ID,
            spellcheck: "false",
          }),
          EditorView.theme({
            "&": { minHeight: "300px", fontSize: "14px", borderRadius: "0.5rem" },
            ".cm-scroller": { fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", minHeight: "300px" },
          }),
          EditorView.updateListener.of((u) => {
            if (!u.docChanged) return;
            const fromUser = u.transactions.some((tr) => tr.isUserEvent("input") || tr.isUserEvent("delete")
              || tr.isUserEvent("undo") || tr.isUserEvent("redo") || tr.isUserEvent("move"));
            if (fromUser) {
              const now = Date.now();
              for (const tr of u.transactions) {
                const { inserted, deleted } = editStats(tr);
                charsRef.current += inserted;
                deletesRef.current += deleted;
              }
              keystrokeTimes.current.push(now);
              // Only the learner's own edits: text the app sets is already the parent's value.
              onChangeRef.current(u.state.doc.toString());
            }
          }),
        ],
      }),
    });
    viewRef.current = view;
    return () => {
      view.destroy();
      viewRef.current = null;
    };
    // The editor is created once; later `value` changes are applied below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Switch highlighting and parsing when the item's language changes.
  useEffect(() => {
    viewRef.current?.dispatch({ effects: languageConf.current.reconfigure(languageSupport(language)) });
  }, [language]);

  // Text set by the app (not typed): replace the document without counting it as typing.
  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const current = view.state.doc.toString();
    if (current !== value) {
      view.dispatch({ changes: { from: 0, to: current.length, insert: value } });
    }
  }, [value]);

  useEffect(() => {
    const timer = setInterval(() => {
      const times = keystrokeTimes.current;
      if (charsRef.current > 0 || deletesRef.current > 0) {
        onKeystrokeMetrics(summarizeKeystrokes(times, lastBatchTsRef.current, charsRef.current, deletesRef.current));
      }
      if (times.length > 0) lastBatchTsRef.current = times[times.length - 1];

      keystrokeTimes.current = [];
      deletesRef.current = 0;
      charsRef.current = 0;
    }, 2000);
    return () => clearInterval(timer);
  }, [onKeystrokeMetrics]);

  return (
    <div>
      <div ref={hostRef} className="border border-slate-700 rounded-lg overflow-hidden" data-testid="code-editor" />
      <p id={EDITOR_HINT_ID} className="mt-1 text-xs text-gray-400">
        Tab indents. To leave the editor with the keyboard, press <kbd>Esc</kbd> then <kbd>Tab</kbd>, or{" "}
        <kbd>Ctrl</kbd>+<kbd>M</kbd> to make Tab move focus.
      </p>
    </div>
  );
}
