# Screen-reader test (VoiceOver on a Mac)

This is the last open check in `docs/ACCESSIBILITY.md`. Automated tests already cover what
a machine can check: the axe audit, keyboard use, reflow, the live regions' text. They can't
tell you what a screen reader actually says, or whether it makes sense. This script is for
one person with a Mac, about 45–60 minutes. It needs no hosting and no payment.

You don't need to know VoiceOver beforehand. Part 1 teaches the six keys you need.

## Short check (about 10 minutes)

An automated walk-through already checked every step below for names, Tab order, announcements
and focus (2026-12-26). This short check is the part only a person can do: listen. If all eight
steps sound as described, the screen-reader item is done. The long script after it is for a
fuller audit.

**Set up.** Start the backend with the offline AI tutor and the frontend (see "Before you start",
"Without Docker"), make sure a study is on (`experiment-active <id> on`), and open
http://localhost:3000 in Safari, signed out. Turn VoiceOver on with Cmd + F5.
VO means Ctrl + Option held together.

| # | Do | You should hear |
|---|---|---|
| 1 | Press Cmd + R to reload. | "Adaptive Load Tutor", then "Email, edit text". |
| 2 | Shift + Tab to "Register", VO + Space. Tab through, fill in a new account, VO + Space on Create Account. | Each field's name; then "Consent to take part…, heading". |
| 3 | Tab: Space on the two required checkboxes, then Tab to "I agree" and VO + Space. | "checked" after each; then "Before you start: a short quiz, heading". |
| 4 | Answer the 12 questions (Tab to a question, arrows to pick), then Submit answers. | Each answer as you move; then the problem's title. |
| 5 | Tab to "Code editor", type x, Esc, Tab, VO + Space on Run tests. Then Tab, VO + Space on Submit. | "Local run: 0 of 3 visible tests passed", then "Wrong…"; you stay on each button. |
| 6 | Tab to "Reveal hint", VO + Space. Then Tab to "Ask for a hint", VO + Space; Tab to "Yes", VO + Space. | "Level 1: …"; the AI reply read on its own; "Thanks for the feedback". |
| 7 | Find "Rate my effort", VO + Space. Tab to "5", VO + Space. | "Effort check: … Rate it from 1 to 9 at the end of the page"; then "Effort rating saved", back on Rate my effort. |
| 8 | VO + U, Form Controls, "Finish learning phase", Return, then VO + Space; Return on the confirmation. Tab to the first slider, Right arrow. | The confirmation read out; "How demanding was the learning phase?, heading"; the slider's number changing. |

Write down only what differed, with what you heard. Then switch the test study off.

## Before you start

1. **Docker Desktop.** Install it from docker.com (free for personal and education use) and
   open it once, so it's running.
2. **Start the app with the offline AI tutor.** In Terminal, in the
   `Adaptive-learning-via-CLE` folder:
   ```
   docker compose -f docker-compose.yml -f docker-compose.check.yml up --build
   ```
   The first build takes a few minutes. Leave this window open. When it settles, the app is
   at http://localhost:3000. The AI tutor here gives canned hints and sends nothing anywhere.
3. **Turn on a short study, with the AI tutor, for the test.** Open a second Terminal
   window in the same folder:
   ```
   docker compose exec -T backend python -m app.cli experiment-create --name a11y-check --config - < docs/study/configs/a11y_check.json
   ```
   It prints `created <id> a11y-check active`. Its learning phase is one minute, so you
   can reach the tests and questionnaires quickly.
   **Without Docker** (backend and frontend in two Terminal windows, as in the README): stop the
   backend with Ctrl + C and start it with the offline AI tutor turned on:
   ```
   cd ~/Developer/Adaptive-learning-via-CLE/backend
   source .venv/bin/activate
   LLM_TUTOR_ENABLED=true LLM_TUTOR_BACKEND=fake uvicorn app.main:app --reload --port 8000
   ```
   Then, in a third window, create the test study (step 3 without Docker):
   ```
   cd ~/Developer/Adaptive-learning-via-CLE/backend
   source .venv/bin/activate
   python -m app.cli experiment-create --name a11y-check --config ../docs/study/configs/a11y_check.json
   ```
   Register a **new** account for the test (for example `sr-test@example.com`): only new
   learners are put into the test study. Leave out `docker compose exec -T backend` from the
   commands under "Afterwards".
4. **Safari, not Chrome.** VoiceOver works best with Safari. In Safari, go to Settings,
   then Advanced, and turn on "Press Tab to highlight each item on a webpage".
5. **Keep a results file open** (the table at the end, copied into Notes or a document).

When you're done, see "Afterwards" at the end to switch the test study off.

## Part 1: VoiceOver basics (5 minutes)

| Do this | Keys |
|---|---|
| Turn VoiceOver on and off | **Cmd + F5** (or press Touch ID three times quickly) |
| Read the next item | **Ctrl + Option + Right arrow** ("VO + Right") |
| Read the previous item | **Ctrl + Option + Left arrow** |
| Press the current button or link | **Ctrl + Option + Space** |
| Move to the next control (buttons, fields) | **Tab** (Shift + Tab goes back) |
| Stop talking | **Ctrl** |
| List headings, links, form controls | **Ctrl + Option + U**, then Left/Right arrows to pick a list, Escape to close |

"VO" below means Ctrl + Option held together. If VoiceOver opens its welcome window,
choose "Use VoiceOver". To slow the voice down: VO + Cmd + Left arrow.

**For each step below:** do the action, listen, and write what you heard into the results
table. A step **passes** if you heard (in any wording) what the "Expect" column says and
could do the task without looking at the screen. If something is silent, confusing or
unreachable, that's a finding. Write down exactly what you heard.

Try the hard steps with your eyes closed, or with the screen dimmed (VO + Fn + Shift +
Minus toggles "screen curtain", a black screen; press it again to turn the screen back on).

## Part 2: The test

### A. Sign in and register

| # | Do | Expect to hear |
|---|---|---|
| A1 | Open http://localhost:3000, turn VoiceOver on. | The page title and "Adaptive Load Tutor, dialog", then "Email, edit text" (the cursor starts in the Email field). |
| A2 | Tab through the dialog. | "Login, toggle button, selected" (or "pressed"), then "Register, toggle button", then "Email, edit text", "Password, secure edit text", "Sign In, button". |
| A3 | Press Register (VO + Space). | "Register … selected". A "Display name" field appears. |
| A4 | Tab to "Display name", type a name; same for Email and Password. Each field says its name when you reach it. | Field names are read even after you've typed in them. Safari may offer to fill or save; that's expected. |
| A5 | First, try to sign in with a wrong password (switch to Login). | The error is read out on its own, without you moving to it. |
| A6 | Register for real: Create Account. | The consent page's heading, "Consent to take part in the Adaptive Load Tutor study, heading level 1". |

### B. Consent

| # | Do | Expect to hear |
|---|---|---|
| B1 | VO + U, Headings list. | The consent title and each section heading in order. |
| B2 | Read the sections with VO + Right. | Plain text, in a sensible order; nothing skipped or read twice. |
| B3 | Tab to the choices. | "I am 18 or older., unchecked, checkbox", "I agree to take part in this study.", "Collect interaction telemetry.", then "Where webcam data goes, group" with two radio buttons, "Keep on this device" (selected) and "Share with the study", then the open-data choice. Before you agree, the optional choices are dimmed. |
| B4 | Check the first three (VO + Space or Space). | "checked" after each. |
| B5 | Press "I agree". | You land on the tutor, in its main area: VoiceOver starts reading the problem title. |

### C. The pre-test (study step)

| # | Do | Expect to hear |
|---|---|---|
| C1 | After consent, the study's pre-test appears. VO + U, Headings. | The test's title. |
| C2 | Move through a question. | The question, its code (read line by line or as a block; note which), then the answer options as radio buttons with their text. |
| C3 | Answer all and press "Submit answers". | "Answer every question to continue." while incomplete. After submitting, the tutor opens with the cursor in its main area. |

### D. Solving a problem

| # | Do | Expect to hear |
|---|---|---|
| D1 | Press Tab once from the top of the page. | "Skip to main content, link". Press it: you are in the main area. |
| D2 | Find "Study progress". | "Study progress, region" and the time-left message. |
| D3 | Read the problem description (VO + Right). | The title, "Difficulty n of 5", the statement, examples. |
| D4 | Tab into the editor. | "Code editor", and that it's editable. Type a line; arrow keys move by character and line, and VoiceOver reads the line you move to. |
| D5 | Press Escape, then Tab. | You leave the editor (Tab inside the editor indents; Escape then Tab moves on). |
| D6 | Run tests. | "Local run: n/m visible tests passed" is read automatically, and you stay on the Run tests button. |
| D7 | Submit a wrong answer on purpose. | "Wrong (n/m passed)" is read automatically, and you stay on the Submit button. If a suggestion card appears, its title and text are read. |
| D8 | Find the load gauge (if shown): VO + U, Headings, "Cognitive Load", then VO + Right. | "Cognitive load 42 out of 100: medium" (numbers vary), or "Cognitive load: collecting data" in the first minute. |
| D9 | Hints: press "Reveal hint (0/3)". | The hint text is read automatically: "Level 1: …". |
| D10 | Fix the code and Submit. | "Correct! (n/n tests passed)". Then "Next Problem, button". |

### E. The effort question

It appears after you solve a problem, or every 3 minutes while you're working.

| # | Do | Expect to hear |
|---|---|---|
| E1 | When it appears (or press "Rate my effort"). | "Effort check:" and the question, "Rate it from 1 to 9 at the end of the page", without moving to it. If nothing is read, note that it was silent. |
| E2 | Tab into it. | "Mental effort, 1 to 9, group", then buttons like "1: Very, very low mental effort". |
| E3 | Wait without answering. | It doesn't close while you're in it (it would close after a minute if you never touched it). |
| E4 | Pick a number. | "Effort rating saved." It closes and you are on the "Rate my effort" button. |

### F. AI tutor

| # | Do | Expect to hear |
|---|---|---|
| F1 | VO + U, Headings: "AI tutor". | Heading "AI tutor", then "Guides you; never gives the answer". |
| F2 | Tab to the question field. | "Ask a question (optional), edit text". |
| F3 | Press "Ask for a hint". | "Thinking…" on the button, then the reply is read automatically. |
| F4 | "Did this help?", then Yes. | "Thanks for the feedback.", and the cursor is on that text. |
| F5 | "More help". | A second, more detailed reply, read automatically. |

### G. Other problem types (if they come up, or via "Practice as")

| # | Do | Expect to hear |
|---|---|---|
| G1 | "Practice as" group, choose the Parsons (order-the-lines) view. | The buttons say which view is chosen. |
| G2 | Tab to a line. | "Line 2: <its code>". Then "Move up" / "Move down" buttons. |
| G3 | Press Move up. | "Moved "<code>" to line 1 of 5." read automatically. |
| G4 | Worked example and completion (blanks) views, if offered. | Steps are read in order; "Fewer blanks" / "More blanks" say what they do and are dimmed when they can't be used. |

### H. Finishing the study

| # | Do | Expect to hear |
|---|---|---|
| H1 | Press "Finish learning phase" (after the 1 minute). | A confirmation dialog that VoiceOver reads; OK continues. |
| H2 | Workload questionnaire ("How demanding was the learning phase?"). | Each question's label, then a slider or choice you can set with the arrow keys, hearing the value. "Continue". |
| H3 | Post-test. | As in C. |
| H4 | Usability questionnaire ("How was the tutor to use?"). | Each statement, then options 1–5 with their meaning. "Submit". |
| H5 | The end. | "You've finished the study. Thank you!" heading. Each new screen in H (and C) starts with its heading read out. |

### I. Privacy page

| # | Do | Expect to hear |
|---|---|---|
| I1 | Find "Privacy & data" link (VO + U, Links) and open it. | The page heading. |
| I2 | Tab through. | Each choice and button by name; "Download my data" and the delete buttons say what they do. |
| I3 | Press a delete button and cancel. | The confirmation is read, and cancelling returns you to the button. |

## Results

Copy this table and fill it in. "Severity" is your judgment: **blocker** (couldn't finish
the step), **major** (finished, but only by looking or guessing), **minor** (worked, but
odd wording or order).

| Step | Pass? | What you heard / what went wrong | Severity |
|---|---|---|---|
| A1 | | | |
| A2 | | | |
| … | | | |

Also note: macOS version, Safari version, and anything that annoyed you even if it worked.

## Afterwards

1. Turn VoiceOver off (Cmd + F5).
2. Switch the test study off, so it can't be mistaken for a real one. List the experiments,
   then stop it by its id:
   ```
   docker compose exec -T backend python -m app.cli experiments
   docker compose exec -T backend python -m app.cli experiment-active <id> off
   ```
3. Stop the app: Ctrl + C in the first Terminal window, then `docker compose down`.
   Your local test data stays in Docker until you run `docker compose down -v`.
4. Send the results table to whoever maintains the code. Each blocker and major finding
   gets fixed and re-checked. Then tick "Screen reader pass" in `docs/ACCESSIBILITY.md`
   and the Accessibility item in `docs/ROADMAP.md`.

## Windows (NVDA), optional

If someone has a Windows PC: install NVDA (free, nvaccess.org) and use Firefox. NVDA's
basics: **Insert** is the NVDA key; **Down arrow** reads the next item; **Tab** moves between
controls; **H** jumps between headings; **Enter** or **Space** activates; **Ctrl** stops
speech. Inside the code editor, NVDA switches to focus mode on its own; press
**Insert + Space** to switch back. The same steps and expectations apply.
