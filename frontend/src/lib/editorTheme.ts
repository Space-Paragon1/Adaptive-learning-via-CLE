// One Dark, with the syntax colours that fell below WCAG AA contrast (4.5:1) lightened.
// Each colour is at least 4.8:1 against the active-line background (#2b313d);
// see src/__tests__/editorTheme.test.ts.
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { oneDarkTheme } from "@codemirror/theme-one-dark";
import { tags as t } from "@lezer/highlight";

export const EDITOR_BACKGROUNDS = { editor: "#282c34", activeLine: "#2b313d" };

export const PALETTE = {
  chalky: "#e5c07b",
  coral: "#ef7a84", // One Dark #e06c75: 4.1:1
  cyan: "#56b6c2",
  ivory: "#abb2bf",
  stone: "#9ba5b7", // One Dark #7d8799: 3.6:1
  malibu: "#61afef",
  sage: "#98c379",
  whiskey: "#d19a66",
  violet: "#d49ce8", // One Dark #c678dd: 4.4:1
  invalid: "#ffffff",
};

const p = PALETTE;

export const accessibleHighlightStyle = HighlightStyle.define([
  { tag: t.keyword, color: p.violet },
  { tag: [t.name, t.deleted, t.character, t.propertyName, t.macroName], color: p.coral },
  { tag: [t.function(t.variableName), t.labelName], color: p.malibu },
  { tag: [t.color, t.constant(t.name), t.standard(t.name)], color: p.whiskey },
  { tag: [t.definition(t.name), t.separator], color: p.ivory },
  {
    tag: [t.typeName, t.className, t.number, t.changed, t.annotation, t.modifier, t.self, t.namespace],
    color: p.chalky,
  },
  {
    tag: [t.operator, t.operatorKeyword, t.url, t.escape, t.regexp, t.link, t.special(t.string)],
    color: p.cyan,
  },
  { tag: [t.meta, t.comment], color: p.stone },
  { tag: t.strong, fontWeight: "bold" },
  { tag: t.emphasis, fontStyle: "italic" },
  { tag: t.strikethrough, textDecoration: "line-through" },
  { tag: t.link, color: p.stone, textDecoration: "underline" },
  { tag: t.heading, fontWeight: "bold", color: p.coral },
  { tag: [t.atom, t.bool, t.special(t.variableName)], color: p.whiskey },
  { tag: [t.processingInstruction, t.string, t.inserted], color: p.sage },
  { tag: t.invalid, color: p.invalid },
]);

export const accessibleOneDark = [oneDarkTheme, syntaxHighlighting(accessibleHighlightStyle)];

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
