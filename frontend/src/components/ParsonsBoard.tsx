"use client";

import { useState } from "react";
import { moveLine } from "../lib/itemTypes";
import type { ParsonsLine } from "../lib/types";

/**
 * A Parsons problem: put the solution's lines in order. Lines keep their
 * indentation; up/down buttons (and Alt+arrow keys) move the focused line.
 */
export default function ParsonsBoard({
  lines,
  onChange,
}: {
  lines: ParsonsLine[];
  onChange: (lines: ParsonsLine[]) => void;
}) {
  // Announced to screen readers after each move (focus stays on the same line, so its
  // new position would otherwise go unsaid).
  const [announcement, setAnnouncement] = useState("");

  function move(i: number, to: number) {
    if (to < 0 || to >= lines.length) return;
    onChange(moveLine(lines, i, to));
    setAnnouncement(`Moved "${lines[i].text.trim()}" to line ${to + 1} of ${lines.length}.`);
    // Keep focus on the moved line so it can be moved again by keyboard.
    requestAnimationFrame(() => document.getElementById(`parsons-${lines[i].id}`)?.focus());
  }

  return (
    <div data-testid="parsons-board">
      <div className="text-xs text-gray-400 mb-2">
        Put the lines in order, then submit. Move a line with its arrows, or focus it and press Alt+↑ / Alt+↓.
      </div>
      <ol className="space-y-1 font-mono text-sm">
        {lines.map((l, i) => (
          <li
            key={l.id}
            id={`parsons-${l.id}`}
            tabIndex={0}
            aria-label={`Line ${i + 1}: ${l.text}`}
            onKeyDown={(e) => {
              if (!e.altKey) return;
              if (e.key === "ArrowUp") { e.preventDefault(); move(i, i - 1); }
              if (e.key === "ArrowDown") { e.preventDefault(); move(i, i + 1); }
            }}
            className="flex items-center gap-2 bg-slate-900 rounded px-2 py-1 focus:outline focus:outline-blue-500"
          >
            <span className="text-gray-400 w-6 text-right select-none">{i + 1}</span>
            <span className="flex-1 whitespace-pre text-gray-200">{" ".repeat(l.indent) + l.text}</span>
            <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => move(i, i - 1)}
              className="px-2 text-gray-300 hover:text-white disabled:opacity-30">↑</button>
            <button type="button" aria-label="Move down" disabled={i === lines.length - 1}
              onClick={() => move(i, i + 1)}
              className="px-2 text-gray-300 hover:text-white disabled:opacity-30">↓</button>
          </li>
        ))}
      </ol>
      <div className="sr-only" role="status" aria-live="polite" data-testid="parsons-announcement">
        {announcement}
      </div>
    </div>
  );
}
