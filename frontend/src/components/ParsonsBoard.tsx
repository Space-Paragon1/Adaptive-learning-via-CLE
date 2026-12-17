"use client";

import { useState } from "react";
import { moveLine } from "../lib/itemTypes";
import type { ParsonsLine } from "../lib/types";
import { GripIcon } from "./ui";

const ARROW = "flex h-11 w-11 items-center justify-center rounded-control text-chalk hover:bg-ledge disabled:text-line disabled:hover:bg-transparent";

/**
 * A Parsons problem: put the solution's lines in order. Lines keep their indentation.
 * A line can be dragged, moved with its arrow buttons, or focused and moved with Alt+arrow keys.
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
  const [dragging, setDragging] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);

  function move(i: number, to: number, focus = true) {
    if (to < 0 || to >= lines.length || to === i) return;
    onChange(moveLine(lines, i, to));
    setAnnouncement(`Moved "${lines[i].text.trim()}" to line ${to + 1} of ${lines.length}.`);
    // Keep focus on the moved line so it can be moved again by keyboard.
    if (focus) requestAnimationFrame(() => document.getElementById(`parsons-${lines[i].id}`)?.focus());
  }

  return (
    <div data-testid="parsons-board">
      <p className="mb-3 text-small text-chalk">
        Put the lines in order, then submit. Drag a line, move it with its arrows, or focus it and press Alt+↑ / Alt+↓.
      </p>
      <ol className="space-y-2 font-mono text-code">
        {lines.map((l, i) => (
          <li
            key={l.id}
            id={`parsons-${l.id}`}
            tabIndex={0}
            draggable
            aria-label={`Line ${i + 1}: ${l.text}`}
            onDragStart={(e) => {
              setDragging(i);
              e.dataTransfer.effectAllowed = "move";
              e.dataTransfer.setData("text/plain", String(i));
            }}
            onDragOver={(e) => {
              e.preventDefault();
              e.dataTransfer.dropEffect = "move";
              if (over !== i) setOver(i);
            }}
            onDragLeave={() => setOver((o) => (o === i ? null : o))}
            onDrop={(e) => {
              e.preventDefault();
              const from = dragging ?? Number(e.dataTransfer.getData("text/plain"));
              setDragging(null);
              setOver(null);
              if (Number.isInteger(from)) move(from, i, false);
            }}
            onDragEnd={() => {
              setDragging(null);
              setOver(null);
            }}
            onKeyDown={(e) => {
              if (!e.altKey) return;
              if (e.key === "ArrowUp") {
                e.preventDefault();
                move(i, i - 1);
              }
              if (e.key === "ArrowDown") {
                e.preventDefault();
                move(i, i + 1);
              }
            }}
            className={`flex cursor-grab items-center gap-3 rounded-inset border bg-code-bg py-0.5 pl-3 pr-1 text-code-text focus:bg-ledge ${
              over === i && dragging !== i ? "border-butter" : "border-edge"
            } ${dragging === i ? "opacity-60" : ""}`}
          >
            <span className="flex w-12 shrink-0 select-none items-center gap-2 text-code-gutter">
              <GripIcon />
              {i + 1}
            </span>
            <span className="min-w-0 flex-1 overflow-x-auto whitespace-pre">{" ".repeat(l.indent) + l.text}</span>
            <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => move(i, i - 1)} className={ARROW}>
              ↑
            </button>
            <button
              type="button"
              aria-label="Move down"
              disabled={i === lines.length - 1}
              onClick={() => move(i, i + 1)}
              className={ARROW}
            >
              ↓
            </button>
          </li>
        ))}
      </ol>
      <div className="sr-only" role="status" aria-live="polite" data-testid="parsons-announcement">
        {announcement}
      </div>
    </div>
  );
}
