# Redesign brief: Adaptive Load Tutor

A brief for redesigning the web app's interface (for example, with Claude Design).
Give the designer this file and the screenshots in [`screenshots/`](screenshots/).

## 1. What the product is

Adaptive Load Tutor is a coding practice tool for beginner programmers (JavaScript and Python).
While a learner works, it estimates their **cognitive load** (how hard they are thinking) from
typing, errors, time, hints and, optionally, the webcam. It then adapts: it may suggest a worked
example, a Parsons puzzle (arranging code lines), or a hint.

It is also a **research instrument**. Learners in a university study give consent, take a short
quiz before and after, and are placed in a study condition. Researchers and instructors view
results on separate pages.

**Users**

| Who | What they do | Where |
|---|---|---|
| Learner (student, 18+) | Solves problems, asks for help, rates effort | Sign-in, consent, tutor, privacy |
| Study participant | The same, plus a pre-test, post-test and progress banner | Study flow on top of the tutor |
| Researcher | Compares conditions, exports data | `/dashboard` |
| Instructor | Sees which problems the class struggles with | `/instructor` |

## 2. What is wrong with the current design

See the screenshots. In short:

- It looks like a plain developer tool: default dark slate, system font, no identity.
- **The load gauge is the core idea of the product but does not stand out.** It sits in a small card
  in the top right, the same weight as everything else.
- The right column (load, AI tutor, hints, webcam) is crowded and long; on a laptop screen the learner
  must scroll to see hints.
- Every panel has the same border and background, so there is no visual hierarchy.
- The problem list cuts off names ("Sum of Two Num...") and gives little sense of progress.
- Test results after Submit are a raw red error block.
- The dashboard and instructor pages are dense tables and charts with little explanation.
- The consent and privacy pages are long walls of text.

## 3. Goals

1. **Calm and focused.** Learners under high load should see less, not more. The editor and the
   problem are the main thing.
2. **Make load visible but not alarming.** The gauge should feel like a helpful signal, not a warning
   light. Show how it changes over time, not only one number.
3. **Help feels close at hand.** Hints, the AI tutor and "Practice as" modes should be easy to find
   without taking over the screen. (A collapsible side panel or tabs are both fine.)
4. **Trustworthy.** Consent, privacy and the webcam choice must read clearly and honestly. This is
   a research study; nothing should look like a dark pattern.
5. **A real identity.** A name treatment, a colour palette and a type pairing that feel like a
   learning product, not an admin panel.
6. **Researcher pages that explain themselves.** Each chart or table gets a one-line "what this shows".

Light mode is welcome as long as dark mode stays available.

## 4. Screens to design

| # | Screen | Screenshot | Must contain |
|---|---|---|---|
| 1 | Sign-in / register dialog | `01-login.png` | Login and Register toggle; Display name, Email, Password fields with visible labels; error message area; Sign In / Create Account button |
| 2 | Consent | `02-consent.png` | Study information text; three checkboxes ("I am 18 or older.", "I agree to take part in this study.", "Collect interaction telemetry."); optional webcam consent; "I agree" button |
| 3 | Tutor, main page | `03-tutor.png` | Top bar (product name, Privacy & data, Dashboard / Class hotspots links for staff, user name, Logout); problem list with difficulty; language picker (JavaScript / Python); problem title, tags, description, examples; "Practice as" modes (Worked example, Step by step, Parsons, Completion, Faded, Problem); code editor; Run tests and Submit; Next Problem |
| 4 | After a wrong answer | `04-after-wrong-answer.png` | Result line ("Wrong (0/6 passed)" / "Correct! (6/6 tests passed)"); error details; the adaptive suggestion card ("policy suggestion") |
| 5 | Hints and AI tutor | `05-hints-and-ai-tutor.png` | Hints panel with "Reveal hint (n/m)"; AI tutor panel with a question box, "Ask for a hint", "Explain my error" and the reply |
| 6 | Effort question | `06-effort-question.png` | "Rate my effort" button; a 1–9 rating (three short questions) with Skip |
| 7 | Parsons view | `07-parsons-view.png` | Code lines to drag **and** to reorder by keyboard, with move buttons |
| 8 | Privacy & data | `08-privacy.png` | What is collected; change choices ("Save my choices"); download my data; delete my study data |
| 9 | Researcher dashboard | `09-researcher-dashboard.png` | Experiment picker; outcomes per arm table; load per problem table; feature correlation heat map; export buttons |
| 10 | Instructor hotspots | `10-instructor-hotspots.png` | Summary numbers; table of problems ranked by struggle |
| 11 | Study pre-test | `11-study-pretest.png` | Study progress banner; 12 multiple-choice questions; submit |

Also cover these states: loading, empty ("No problem activity recorded yet."), server error,
webcam on ("Webcam: Active"), webcam off, and "Stuck? You can move on in 1:30" (a countdown that
appears in the study).

## 5. Fixed rules (please do not break these)

**Accessibility (WCAG 2.1 AA). The app is tested for this automatically.**

- Text contrast at least 4.5:1 (3:1 for large text and for icons and borders that carry meaning).
- Never use colour alone to show meaning. Load level shows a word ("Low", "Medium", "High") as well
  as a colour; right/wrong shows a word as well as green/red.
- Every input has a **visible** label (not only a placeholder).
- Everything works by keyboard, with a visible focus ring. Parsons lines must be movable without a mouse.
- Touch targets at least 24×24 px (44×44 preferred).
- Respect "reduce motion": no animation that cannot be turned off; the gauge may move but must not flash.
- Test results and new hints are announced to screen readers (they stay as live regions in code).

**Wording that the automated tests look for.** Restyle these freely, but keep the text the same, or
tell the developer so the tests can be updated with it:

- Buttons: Register, Login, Sign In, Create Account, I agree, Run tests, Submit, Next Problem,
  Ask for a hint, Rate my effort, Save my choices, Parsons (and the other "Practice as" names).
- Labels: Code editor, Display name, Email, Password, Enable (webcam), I am 18 or older.,
  I agree to take part in this study., Collect interaction telemetry.
- Headings and links: Adaptive Load Tutor, Cognitive Load, Privacy & data, Dashboard, Class hotspots.
- Messages: "Correct! (x/y tests passed)", "Wrong (x/y passed)", "Local run: x/y visible tests passed",
  "Webcam: Active" / "Webcam: Off", "Your choices have been saved.", "Your study data has been deleted."

**Research rules**

- The study can hide parts of the interface for some groups (for example, no load gauge, or no AI tutor).
  The layout must still look complete when the gauge, the AI tutor, the hints or the webcam panel are
  absent.
- The webcam choice has two options with equal visual weight: "Keep on this device" (default) and
  "Share with the study". Do not nudge learners towards sharing.
- Consent cannot be pre-ticked.

## 6. Technical constraints

- Next.js and React with **Tailwind CSS**. A design that maps to Tailwind tokens (colours, spacing,
  radius, font sizes) is the easiest to build. Please give the palette as hex values with names.
- The code editor is CodeMirror; its theme can be changed (background, text, syntax colours).
- Charts are drawn in plain SVG/HTML, so any simple chart style is possible.
- Target screens: laptop 1280–1440 px wide first; must still work at 768 px (tablet) and be readable
  on a phone (stacked).
- Web fonts are fine if they are free (for example, from Google Fonts).

## 7. What to hand back

1. A style guide: colours (with names and hex), type scale, spacing, radius, shadows, icon style.
2. Mock-ups of screens 1–11 at 1440 px, plus screen 3 at 768 px and phone width.
3. The states listed in section 4.
4. Components: buttons (primary, secondary, quiet), inputs, cards/panels, tabs, the load gauge
   (low, medium, high, unknown), result banners (correct, wrong, error), the policy suggestion card,
   table and chart styles.
5. Notes on anything in section 5 that the design changes, so the developer can update the tests.
