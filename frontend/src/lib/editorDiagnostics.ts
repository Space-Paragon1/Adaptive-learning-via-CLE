import { ensureSyntaxTree } from "@codemirror/language";
import type { Diagnostic } from "@codemirror/lint";
import type { EditorState, Transaction } from "@codemirror/state";

/**
 * Inline syntax-error markers from the editor's own parse tree (Lezer recovers
 * from errors and marks where; no code is run). One marker per line, at the
 * first error on it, so a single missing brace doesn't paint the whole file.
 */
export function syntaxDiagnostics(state: EditorState, timeoutMs = 200): Diagnostic[] {
  const tree = ensureSyntaxTree(state, state.doc.length, timeoutMs);
  if (!tree) return [];
  const out: Diagnostic[] = [];
  const seenLines = new Set<number>();
  tree.iterate({
    enter: (node) => {
      if (!node.type.isError) return;
      const line = state.doc.lineAt(node.from);
      if (seenLines.has(line.number)) return;
      seenLines.add(line.number);
      // An error node is often empty (a missing token): mark at least one character.
      const from = node.from;
      const to = Math.max(node.to, Math.min(from + 1, line.to));
      out.push({ from, to: to > from ? to : from, severity: "error", message: syntaxMessage(state, from) });
    },
  });
  return out;
}

function syntaxMessage(state: EditorState, pos: number): string {
  const ch = state.doc.sliceString(pos, pos + 1);
  if (pos >= state.doc.length) return "Syntax error: the code ends early (a missing } or ) ?)";
  return ch.trim() ? `Syntax error near "${ch}"` : "Syntax error: something is missing here";
}

/** Characters typed and deleted by one transaction, for keystroke telemetry. */
export function editStats(tr: Pick<Transaction, "changes">): { inserted: number; deleted: number } {
  let inserted = 0;
  let deleted = 0;
  tr.changes.iterChanges((fromA, toA, _fromB, _toB, text) => {
    deleted += toA - fromA;
    inserted += text.length;
  });
  return { inserted, deleted };
}
