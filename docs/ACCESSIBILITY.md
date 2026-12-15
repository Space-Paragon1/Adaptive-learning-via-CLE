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

## What automation cannot show

Automated rules find only part of the WCAG failures. Before claiming AA, run a manual check:

- [ ] Screen reader pass (NVDA + Firefox, VoiceOver + Safari): register, consent, solve a problem,
      open a hint, rate effort, finish the post-test.
- [ ] Parsons board: reorder lines with the keyboard alone and hear the new order announced.
- [ ] 200% zoom and 320 px width (reflow) on the tutor page.
- [ ] Load gauge and effort probes: is the meaning available without colour and without sight?
- [ ] Time limits: the "move on" timer and anchor trials — can a learner who needs more time get it
      (WCAG 2.2.1)?
- [ ] Webcam features: the tutor works fully with the webcam off (it does by design; confirm).
