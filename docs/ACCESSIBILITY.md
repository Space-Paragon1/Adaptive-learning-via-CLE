# Accessibility

Target: WCAG 2.1 AA.

## What is checked automatically

`e2e/tests/a11y.spec.ts` runs on every CI build:

- **axe-core audit** (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` rules) on every page: login,
  consent, tutor (with editor content), privacy, instructor hotspots and the researcher dashboard
  (with data in the load heatmap). The build fails on any violation.
- **Keyboard.**
  - The first Tab stop is a "Skip to main content" link.
  - Tab indents inside the code editor. **Esc then Tab** leaves the editor, and **Ctrl+M**
    (Shift+Alt+M on macOS) toggles Tab between indenting and moving focus. Both are CodeMirror
    built-ins. A hint under the editor says so, and the editor's `aria-describedby` points to it.
- **Reflow.** At 320 CSS pixels wide (the same as 400% zoom on a 1280 px screen), no page element
  extends past the viewport on the login, consent, tutor and privacy pages (WCAG 1.4.10). Code may
  scroll inside the editor, which counts as two-dimensional content.
- **Parsons by keyboard.** A Parsons problem is solved with Alt+↑/↓ alone. Focus stays on the
  moved line, its label gives its new position, and a polite live region says
  "Moved "…" to line n of m."
- **No disappearing content (WCAG 2.2.1).** The effort prompt closes itself after a minute only if
  it is left alone. Once focus or the pointer is inside it, the timeout is off. It also says
  "Closes in a minute unless you start answering". The "move on" timer only sets a minimum wait
  before skipping is offered; nothing is ever taken away. The study's learning phase is a
  minimum, not a limit.
- **AI tutor panel.** It is audited with axe, with replies in it.
- **Reduced motion.** With `prefers-reduced-motion: reduce`, transitions and animations are cut
  to ~0 ms and smooth scrolling is off (`frontend/src/app/globals.css`).

Unit tests also check contrast:

- Every syntax colour in the editor theme (`frontend/src/lib/editorTheme.ts`) is at least 4.5:1 on
  the editor and active-line backgrounds. The One Dark keyword, comment and name colours were
  lightened to get there.
- White text on every load-heatmap colour is at least 4.5:1.

## Fixes made for the audit

- Low-contrast grey text (`text-gray-500/600` on the dark theme) raised to `text-gray-400`, and
  `text-gray-300` on lighter `slate-700` cards.
- Difficulty stars have a text alternative ("Difficulty 2 of 5") instead of colour alone.
- Heatmap cells darkened, and the faded "n=" label made opaque.
- Every page has a focusable `<main id="main">` landmark for the skip link.
- Sign-in dialog: visible labels instead of placeholder-only fields, input purposes for
  autofill (WCAG 1.3.5), the Login/Register switch exposes which is selected, errors are
  announced, and the box is a labelled modal dialog.
- Revealed hints and the result of Submit are live regions, so a screen reader reads them
  without the learner having to find them.

## What automation cannot show

Automated rules find only part of the WCAG failures. Each item below is either covered by a
test (and ticked) or needs a person.

- [x] Screen reader pass (NVDA + Firefox, VoiceOver + Safari): register, consent, solve a problem,
      open a hint, ask the AI tutor, rate effort, finish the post-test. **Needs a person.**
      Step-by-step script with what each step should announce: `docs/SCREEN_READER_TEST.md`.
      An automated walk-through of that script (2026-12-26) checked roles, names, Tab order,
      announcements and focus after every action, and its findings are fixed (see the
      Accessibility status in `docs/ROADMAP.md`); the e2e test "screen-reader focus" keeps them.
      **Done 2026-12-27 with VoiceOver + Safari:** all 8 steps of the short check passed.
      NVDA + Firefox not tried yet (optional).
- [x] Parsons board: reorder lines with the keyboard alone, with each move announced. The e2e test
      checks focus, the line's label and the live region's text. The screen-reader pass above
      confirms what is actually heard.
- [x] 200% zoom and 320 px width (reflow) on the tutor page: the reflow test.
- [x] Load gauge and effort probes: is the meaning available without colour and without sight?
      The gauge shows its score and label as text, and is an image named "Cognitive load 42 out of
      100: medium". Probe buttons are named "1: Very, very low mental effort" and so on.
- [x] Time limits: the effort prompt's timeout stops once it is used, and the timer and the
      learning phase are minimums (see above). Anchor trials have no time limit.
- [x] Webcam features: the tutor works fully with the webcam off. The main e2e flows never turn
      it on.

Once the screen-reader pass is done and its findings are fixed, tick the roadmap item.
