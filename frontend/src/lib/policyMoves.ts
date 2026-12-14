import type { PolicyDecision } from "./types";

export type PolicyTrigger = "wrong_answer" | "high_load" | "next_problem" | "manual";

export interface Suggestion {
  title: string;
  body: string;
  accept: string;
}

/** What to offer the learner for a decision; null when the move is to carry on. */
export function suggestionFor(d: Pick<PolicyDecision, "action">): Suggestion | null {
  switch (d.action) {
    case "worked_example":
      return {
        title: "Study a worked example first?",
        body: "See a full solution with each step labelled, then try the problem with part of it left for you.",
        accept: "Show the example",
      };
    case "parsons":
      return {
        title: "Try putting the lines in order?",
        body: "All the lines of a solution are here, shuffled. Arrange them instead of writing from scratch.",
        accept: "Arrange the lines",
      };
    case "subgoals":
      return {
        title: "Break it into steps?",
        body: "Walk through the solution one labelled step at a time.",
        accept: "Show the steps",
      };
    case "hint":
      return { title: "A small hint?", body: "Open the first hint for this problem.", accept: "Show the hint" };
    case "harder":
      return {
        title: "Ready for something harder?",
        body: "You're doing well: the next problem can be a level up.",
        accept: "Harder problem",
      };
    default:
      return null;
  }
}

/** At most one load-triggered suggestion per problem per ``gapMs``; other triggers always ask. */
export function shouldAsk(
  trigger: PolicyTrigger,
  lastAskedAt: number | null,
  now: number,
  gapMs = 90_000,
): boolean {
  if (trigger !== "high_load") return true;
  return lastAskedAt === null || now - lastAskedAt >= gapMs;
}
