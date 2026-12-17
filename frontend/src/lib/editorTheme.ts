// Chalkboard editor theme. Every syntax colour is at least 4.5:1 against both the editor
// background and the current-line background; see src/__tests__/editorTheme.test.ts.
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorView } from "@codemirror/view";
import { tags as t } from "@lezer/highlight";

export const EDITOR_BACKGROUNDS = { editor: "#0F1A16", activeLine: "#1B2D26" };

export const PALETTE = {
  text: "#E6EADF",
  keyword: "#F2B3C6",
  function: "#9FD0EA",
  string: "#A9E0B8",
  number: "#F3D67C",
  comment: "#A3B5A9",
  gutter: "#8DA396",
};

const p = PALETTE;

export const chalkboardHighlightStyle = HighlightStyle.define([
  { tag: [t.keyword, t.operatorKeyword, t.controlKeyword, t.definitionKeyword, t.moduleKeyword], color: p.keyword },
  { tag: [t.function(t.variableName), t.function(t.propertyName), t.labelName], color: p.function },
  { tag: [t.string, t.special(t.string), t.regexp, t.inserted], color: p.string },
  {
    tag: [t.number, t.bool, t.atom, t.typeName, t.className, t.constant(t.name), t.standard(t.name)],
    color: p.number,
  },
  { tag: [t.comment, t.meta], color: p.comment, fontStyle: "italic" },
  { tag: [t.name, t.propertyName, t.definition(t.name), t.operator, t.punctuation, t.separator], color: p.text },
  { tag: t.strong, fontWeight: "bold" },
  { tag: t.emphasis, fontStyle: "italic" },
  { tag: t.link, color: p.function, textDecoration: "underline" },
  { tag: t.invalid, color: "#FFB3A8" },
]);

export const chalkboardEditorTheme = EditorView.theme(
  {
    "&": { color: p.text, backgroundColor: EDITOR_BACKGROUNDS.editor, fontSize: "15px" },
    ".cm-content": {
      caretColor: "#F3D67C",
      fontFamily: "var(--font-mono), Menlo, monospace",
      lineHeight: "25px",
      padding: "12px 0",
    },
    ".cm-cursor, .cm-dropCursor": { borderLeftColor: "#F3D67C", borderLeftWidth: "2px" },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": {
      backgroundColor: "#345045",
    },
    ".cm-activeLine": { backgroundColor: EDITOR_BACKGROUNDS.activeLine },
    ".cm-activeLineGutter": { backgroundColor: EDITOR_BACKGROUNDS.activeLine, color: p.text },
    ".cm-gutters": {
      backgroundColor: EDITOR_BACKGROUNDS.editor,
      color: p.gutter,
      border: "none",
      fontFamily: "var(--font-mono), Menlo, monospace",
    },
    ".cm-lineNumbers .cm-gutterElement": { padding: "0 12px 0 16px" },
    ".cm-matchingBracket, .cm-nonmatchingBracket": { backgroundColor: "#2C4439", outline: "1px solid #7C9788" },
    ".cm-tooltip": { backgroundColor: "#1B2D26", color: "#F3F1E7", border: "1px solid #7C9788" },
    ".cm-diagnostic-error": { borderLeftColor: "#FFB3A8" },
    ".cm-diagnostic-warning": { borderLeftColor: "#F5BE8E" },
    ".cm-panels": { backgroundColor: "#1B2D26", color: "#F3F1E7" },
  },
  { dark: true },
);

export const chalkboardEditor = [chalkboardEditorTheme, syntaxHighlighting(chalkboardHighlightStyle)];

/** WCAG relative-luminance contrast ratio between two #rrggbb colours. */
export function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5]
      .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [lum(a), lum(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
