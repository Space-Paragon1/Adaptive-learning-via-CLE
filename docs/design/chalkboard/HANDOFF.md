# Adaptive Load Tutor: Chalkboard design handoff

Canvas with every screen: https://claude.ai/code/artifact/54421167-85c5-422a-a4cb-1e2508d3e7e2
Page 1 compares the three early directions. Only **Chalkboard** was chosen; ignore Tide and Workbook.
All numbers in the dashboard and hotspots mock-ups are example data, not results.

## 1. Check these first

- **Ask your ethics board before changing the consent page.** The study text is word for word the same, but the layout and the webcam control are different.
- **The consent text does not mention “Keep on this device”.** It says “Only those numbers are sent”, which is only true for “Share with the study”. Fixing it means a new consent version.
- **A network failure on Submit shows “Wrong (0/0 passed)”.** The learner did nothing wrong. Show the new error banner instead.

## 2. Tailwind (v3)

Replace `theme.extend` in `frontend/tailwind.config.ts`. The main panel colour is called `surface`, not
`slate`, so it does not clash with the `slate-800` classes still in the code while you migrate.

```ts
theme: {
  extend: {
    colors: {
        board: "#14221D", // Page background, side columns
        surface: "#1B2D26", // Main work area, panels, dialogs
        ledge: "#2C4439", // Selected rows, quiet buttons, tags
        line: "#345045", // Dividers (decorative only)
        edge: "#7C9788", // Borders of buttons, inputs and cards
        chalk: "#F3F1E7", // Main text
        dust: "#B3C2B7", // Secondary text, captions, placeholders
        butter: "#F3D67C", // Main button, focus ring, links, current item
        "butter-ink": "#1A241C", // Text on butter
        correct: "#A9E0B8", // Correct: text and icon
        "correct-bg": "#1F3D30", // Correct: banner
        wrong: "#F5BE8E", // Wrong: text and icon
        "wrong-bg": "#3A2E1F", // Wrong: banner
        error: "#FFB3A8", // Error, delete: text and icon
        "error-bg": "#42261F", // Error: banner
        load: {
          low: "#9FD0EA",
          medium: "#C3BBF4",
          high: "#F2B3C6",
          track: "#4A6A5C",
        },
        code: {
          bg: "#0F1A16",
          line: "#1B2D26",
          text: "#E6EADF",
          keyword: "#F2B3C6",
          function: "#9FD0EA",
          string: "#A9E0B8",
          number: "#F3D67C",
          comment: "#A3B5A9",
          gutter: "#8DA396",
        },
    },
    fontFamily: {
      head: ["var(--font-head)", "Rockwell", "Georgia", "serif"],
      sans: ["var(--font-sans)", "Segoe UI", "sans-serif"],
      mono: ["var(--font-mono)", "Menlo", "monospace"],
    },
    fontSize: {
      display: ["32px", "38px"],
      title: ["24px", "29px"],
      heading: ["19px", "24px"],
      gauge: ["38px", "38px"],
      body: ["16px", "24px"],
      ui: ["15px", "22px"],
      small: ["14px", "21px"],
      caption: ["13px", "20px"],
      code: ["15px", "25px"],
    },
    borderRadius: { tag: "4px", control: "6px", inset: "8px", panel: "10px" },
    boxShadow: { float: "0 16px 40px rgba(0,0,0,.45)" },
  },
},
```

The old `load.low / med / high` becomes `load.low / medium / high`. Spacing is Tailwind's default scale.

## 3. Fonts and base styles

In `frontend/src/app/layout.tsx` (`next/font` serves the files itself, so no request leaves for Google,
which your "no external hosts" webcam test needs):

```tsx
import { Zilla_Slab, IBM_Plex_Sans, IBM_Plex_Mono } from "next/font/google";
const head = Zilla_Slab({ subsets: ["latin"], weight: ["600", "700"], variable: "--font-head" });
const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-sans" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono" });
// <html lang="en" className={`${head.variable} ${sans.variable} ${mono.variable}`}>
// <body className="bg-board text-chalk font-sans min-h-screen">
```

In `globals.css`, remove the `font-family` on `body`, keep the reduced-motion block, and add:

```css
:root { color-scheme: dark; accent-color: #F3D67C; }
:focus-visible { outline: 3px solid #F3D67C; outline-offset: 2px; }
::placeholder { color: #B3C2B7; opacity: 1; }
```

## 4. Code editor (`lib/editorTheme.ts`)

| Part | Value |
|---|---|
| Background / current line | `#0F1A16` / `#1B2D26` |
| Plain text | `#E6EADF` |
| Keywords | `#F2B3C6` |
| Function names | `#9FD0EA` |
| Strings | `#A9E0B8` |
| Numbers, types | `#F3D67C` |
| Comments | `#A3B5A9` |
| Line numbers | `#8DA396` |

All are at least 4.5:1 on the current line.

## 5. What to build, by file

| File | Screen on the canvas |
|---|---|
| `Navbar.tsx` | Every screen; phone version on page 5 |
| `AuthModal.tsx` | 1, 1b |
| `ConsentForm.tsx`, `app/privacy/page.tsx` | 2, 8 |
| `Tutor.tsx` (layout) | 3, 3b, 768 px, phone |
| `LoadGauge.tsx` | Style guide, "Load gauge and results" |
| `ProblemSidebar.tsx`, `ProblemDescription.tsx`, `LanguagePicker.tsx` | 3 |
| `AiTutorPanel.tsx`, `HintPanel.tsx`, `WebcamPanel.tsx`, `WebcamFeatures.tsx` | 5, webcam states |
| `EffortProbe.tsx` | 6, 6b |
| `ParsonsBoard.tsx` | 7 |
| `StudyBanner.tsx`, `StudyFlow.tsx` | 11, countdown |
| `components/dashboard/*`, `app/dashboard/page.tsx` | 9, empty states |
| `app/instructor/page.tsx` | 10 |
| `ErrorBoundary.tsx` | Server error |

Suggested order: Tailwind and fonts, then Navbar, buttons and inputs, then the tutor, then the rest.

**Gauge.** 31 ticks over a half circle; tick `i` is lit when `i / 30 * 100 <= score`. The trend line needs
history that the app does not keep yet: store the last 10 minutes of `/load` results in `Tutor.tsx`
(one point a minute is enough). Cut-offs stay as they are: below 0.33 Low, below 0.66 Medium, else High.
Keep one `h2` named "Cognitive Load" and the `aria-label` with the number and the word.

**Problem list.** Group by `difficulty`, and open only the level of the current problem. Show solved counts
per level. Names wrap; never cut them off.

**Breakpoints.** From 1280 px: three columns (about 280 / rest / 320). Below that the gauge becomes a strip
under the top bar and the problem list folds into a "Problems" row. Help goes below the editor: two columns
at 768 px, one on a phone.

**When parts are hidden.** With no gauge, the problem list moves up to the top of the left column. With no AI
tutor, Hints moves up. Nothing else changes.

**Not drawn.** Worked example, Step by step, Completion and Faded; the NASA-TLX and SUS surveys; the
"objective anchor" table; and the thank-you pages. Build them from the same panels, banners and table style.

## 6. Wording

- **Nothing from section 5 changed.** Every button, label, heading and message your tests look for has the same text. Email, Password, Display Name and “Ask a question (optional)” also keep their placeholders, because the tests find the fields that way.
- **Quiz intro: “Six questions” is now “Twelve questions”.** The quiz has 12 questions and the old sentence was wrong. The post-test and follow-up quiz say “Six” too, so change all three in StudyFlow.tsx.
- **Load words: “LOW”, “MED”, “HIGH” are now “Low”, “Medium”, “High”.** As section 5 asks. A short line is added under the gauge: “Plenty of room to think.”, “A steady, productive stretch.”, “This one is asking a lot.”
- **Parsons help text now starts “Drag a line,”.** Because lines can now be dragged.
- **New text** “What this shows” lines, “Your level appears after a little typing.”, “We couldn’t check your answer.”, “3 of 12 answered”, and one line under each data button on the privacy page.

## 7. Different from the brief or the app today

- **Hints, AI tutor and webcam are stacked, not in tabs.** Nothing is hidden, so your tests should not need extra clicks (they have not been run on this design). AI tutor comes first because its error message says “use the hints below”.
- **The suggestion card is under the result, not above the editor.** It answers the wrong answer, so it sits next to it.
- **The effort question is one question with three wordings, not three questions.** This is how the app works. Screen 6b shows all three.
- **The webcam choice on the consent page is two equal options instead of a checkbox.** “Share with the study” keeps the text “Allow webcam features (…)” and sets the same consent value. “Keep on this device” is the default and shares nothing.
- **The dashboard shows the experiment first, sessions last.** It answers “did the arms differ?” before the detail.
- **Dark theme only.** The brief allows this. A light theme would need a second set of colour values.
- **Export buttons** The app has an address for all events (/export/csv) but no button. “Export outcomes” and “Export load table” are new and need building.
- **The progress steps on the pre-test are new.** Today only the learning phase has a banner.

## 8. Tests

- **editorTheme.test.ts:** Checks the old editor colours. Update EDITOR_BACKGROUNDS and PALETTE with the new values.
- **Keep in the Parsons list:** The code text must stay the second span in each line. Put the drag handle inside the first span, with the number.
- **Keep on buttons:** A short colour transition. The reduced-motion test checks that one exists.
- **Keep the ids and test ids:** auth-title, ai-tutor-title, policy-suggestion, submit-result, parsons-board, parsons-announcement, hotspot, hotspot-summary, no-hotspots, on-device-status, load-on-device, worked-example, code-editor.
- **New tests worth adding:** Dragging a Parsons line, and no sideways scroll at 320 px on the new top strip.
