import { EditorState } from "@codemirror/state";
import { javascript } from "@codemirror/lang-javascript";
import { editStats, syntaxDiagnostics } from "../lib/editorDiagnostics";

const state = (doc: string) => EditorState.create({ doc, extensions: [javascript()] });

describe("syntaxDiagnostics", () => {
  it("is silent on valid code", () => {
    expect(syntaxDiagnostics(state("function sum(a, b) {\n  return a + b;\n}\n"))).toEqual([]);
  });

  it("marks the line with the error", () => {
    const s = state("function sum(a, b) {\n  return a + ;\n}\n");
    const d = syntaxDiagnostics(s);
    expect(d.length).toBeGreaterThan(0);
    expect(s.doc.lineAt(d[0].from).number).toBe(2);
    expect(d[0].severity).toBe("error");
  });

  it("reports code that ends early", () => {
    const d = syntaxDiagnostics(state("function sum(a, b) {\n  return a + b;\n"));
    expect(d.some((x) => /ends early|missing/.test(x.message))).toBe(true);
  });

  it("gives at most one marker per line", () => {
    const s = state("let x = ) ) ) ;\n");
    const lines = syntaxDiagnostics(s).map((x) => s.doc.lineAt(x.from).number);
    expect(new Set(lines).size).toBe(lines.length);
  });
});

describe("editStats", () => {
  it("counts inserted and deleted characters", () => {
    const s = state("hello world");
    const tr = s.update({ changes: [{ from: 0, to: 5, insert: "hi" }, { from: 11, insert: "!" }] });
    expect(editStats(tr)).toEqual({ inserted: 3, deleted: 5 });
  });
});
