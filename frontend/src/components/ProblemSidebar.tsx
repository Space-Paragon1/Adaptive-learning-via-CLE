"use client";

import { useState } from "react";
import type { ProblemListItem } from "../lib/types";
import { CheckIcon, ChevronDownIcon, ChevronIcon } from "./ui";

/** Problems grouped by difficulty level, in level order. */
export function groupByLevel(problems: ProblemListItem[]): [number, ProblemListItem[]][] {
  const groups = new Map<number, ProblemListItem[]>();
  for (const p of problems) {
    const list = groups.get(p.difficulty) ?? [];
    list.push(p);
    groups.set(p.difficulty, list);
  }
  return [...groups.entries()].sort((a, b) => a[0] - b[0]);
}

/**
 * The problem list. Only the current problem's level is open at first; each level shows how
 * many are solved. Below 1280 px the whole list folds into a "Problems" row.
 */
export default function ProblemSidebar({
  problems,
  solvedIds,
  currentId,
  onSelect,
}: {
  problems: ProblemListItem[];
  solvedIds: Set<string>;
  currentId: string | null;
  onSelect: (id: string) => void;
}) {
  const levels = groupByLevel(problems);
  const currentLevel = problems.find((p) => p.id === currentId)?.difficulty ?? levels[0]?.[0] ?? 1;
  // Levels the learner opened or closed by hand; the current level is open unless closed.
  const [opened, setOpened] = useState<Set<number>>(() => new Set());
  const [closed, setClosed] = useState<Set<number>>(() => new Set());
  const [folded, setFolded] = useState(true);
  const isOpen = (level: number) => opened.has(level) || (level === currentLevel && !closed.has(level));

  const solvedIn = (list: ProblemListItem[]) => list.filter((p) => solvedIds.has(p.id)).length;
  const totalSolved = problems.filter((p) => solvedIds.has(p.id)).length;
  const current = levels.find(([l]) => l === currentLevel)?.[1] ?? [];

  const toggle = (level: number) => {
    const without = (s: Set<number>) => new Set([...s].filter((l) => l !== level));
    if (isOpen(level)) {
      setOpened(without);
      setClosed((s) => new Set([...s, level]));
    } else {
      setClosed(without);
      setOpened((s) => new Set([...s, level]));
    }
  };

  return (
    <section aria-labelledby="problems-title">
      {/* Below 1280 px: one row that opens the list. */}
      <button
        type="button"
        aria-expanded={!folded}
        aria-controls="problem-levels"
        onClick={() => setFolded((f) => !f)}
        className="flex min-h-[56px] w-full items-center gap-3 px-4 text-left xl:hidden"
      >
        <span className="font-head text-heading font-bold text-chalk">Problems</span>
        <span className="flex-1 text-small text-dust">
          Level {currentLevel}, {solvedIn(current)} of {current.length} solved
        </span>
        <ChevronDownIcon className={`text-chalk transition-transform ${folded ? "" : "rotate-180"}`} />
      </button>

      <div id="problem-levels" className={`${folded ? "hidden" : ""} px-2 pb-4 xl:block xl:pt-5`}>
        <div className="mb-3 hidden items-baseline justify-between px-2 xl:flex">
          <h2 id="problems-title" className="heading">
            Problems
          </h2>
          <span className="text-small text-dust">
            {totalSolved} of {problems.length} solved
          </span>
        </div>
        <h2 className="sr-only xl:hidden">Problems</h2>

        {levels.map(([level, list]) => {
          const open = isOpen(level);
          const solved = solvedIn(list);
          return (
            <div key={level} className="border-b border-line last:border-b-0">
              <button
                type="button"
                aria-expanded={open}
                onClick={() => toggle(level)}
                className="flex min-h-[44px] w-full items-center gap-2 px-2 text-left text-small font-semibold text-chalk"
              >
                <span className="flex-1">Level {level}</span>
                <span className="font-normal text-dust">
                  {solved} of {list.length}
                </span>
                <ChevronIcon className={`text-dust transition-transform ${open ? "rotate-90" : ""}`} />
              </button>
              {open && (
                <>
                  <div aria-hidden="true" className="mb-2 flex gap-[3px] px-2">
                    {list.map((p) => (
                      <span
                        key={p.id}
                        className={`h-1 flex-1 rounded-full ${solvedIds.has(p.id) ? "bg-correct" : "bg-ledge"}`}
                      />
                    ))}
                  </div>
                  <ul className="pb-2">
                    {list.map((p) => {
                      const isSolved = solvedIds.has(p.id);
                      const active = p.id === currentId;
                      return (
                        <li key={p.id}>
                          <button
                            type="button"
                            onClick={() => onSelect(p.id)}
                            aria-current={active ? "true" : undefined}
                            className={`flex min-h-[40px] w-full items-center gap-3 rounded-inset px-2 py-2 text-left text-small transition-colors duration-150 ${
                              active ? "bg-ledge font-semibold text-chalk" : "text-chalk hover:bg-surface"
                            }`}
                          >
                            <span aria-hidden="true" className="flex w-4 justify-center">
                              {active ? (
                                <span className="h-2.5 w-2.5 rounded-full bg-butter" />
                              ) : isSolved ? (
                                <CheckIcon className="text-correct" />
                              ) : (
                                <span className="h-2.5 w-2.5 rounded-full border-[1.5px] border-dust" />
                              )}
                            </span>
                            <span className="flex-1 break-words">{p.title}</span>
                          </button>
                          {isSolved && <span className="sr-only">solved</span>}
                        </li>
                      );
                    })}
                  </ul>
                </>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
