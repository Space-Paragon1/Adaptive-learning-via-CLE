# Running the pilot on one laptop

The pilot (`docs/study/pilot_plan.md`) has 8–12 people, one at a time, with you in the
room. It doesn't need hosting: the whole system runs on your laptop, and each participant
uses that laptop. That makes the pilot free, and it can happen before the paid deployment.

**Only after IRB approval.** Pilot participants are real participants. Run the steps up
to "Dry run" any time; invite real people only once the IRB has approved the protocol
(`docs/study/irb/README.md`) and the approval covers the pilot.

## What you need

- The laptop you'll run sessions on, with **disk encryption on** (on a Mac: System
  Settings, Privacy & Security, FileVault). Pilot data is personal data.
- **Docker Desktop** (free for personal and education use; docker.com), running.
- This repository, up to date (`git pull`).
- About 75 minutes per participant: consent and pre-test 15, learning 30, questionnaires
  and post-test 20, debrief 5–10.

## One-time setup (15 minutes)

All commands run in Terminal, in the `Adaptive-learning-via-CLE` folder.

1. Make the pilot's private passwords (stored in `.env`, never committed):
   ```
   deploy/pilot/pilot.sh setup
   ```
2. Build and start everything. The first build takes several minutes:
   ```
   deploy/pilot/pilot.sh up
   ```
   Check with `deploy/pilot/pilot.sh status` until every service says "running" or
   "healthy". Then open http://localhost:3000.
3. Register your own researcher account on that page, then make it the admin:
   ```
   deploy/pilot/pilot.sh admin you@your-university.edu
   ```
   Reload the page: you now see the researcher dashboard link.

Compared with the developer setup (`docker-compose.yml`), the pilot setup
(`docker-compose.pilot.yml`) uses its own random passwords, keeps the database closed to
the network, only answers on this laptop, and keeps its data apart from any test data.

## Dry run (before any participant)

Do the whole session yourself once, with a throwaway account, exactly as a participant would:

1. Start a practice study: `deploy/pilot/pilot.sh study dry-run`
2. In a private browser window, register a new account (e.g. `dryrun1@example.com`), give
   consent, take the pre-test, work for the full 30 minutes, finish the questionnaires.
3. Check the export works:
   ```
   deploy/pilot/pilot.sh experiments
   deploy/pilot/pilot.sh export <the dry-run id>
   ```
   The file appears in `pilot-data/`.
4. Stop the practice study and note its id, so it's never mixed up with the pilot:
   ```
   deploy/pilot/pilot.sh stop-study <the dry-run id>
   ```

Fix anything that confused you before inviting anyone.

## Start the pilot study

```
deploy/pilot/pilot.sh study pilot-2027-01
```

Note the id it prints. It uses `docs/study/configs/two_arm.json`: control vs adaptive,
30 minutes of learning, retention test after 7 days, 2 objective-anchor pairs. Only one
study runs at a time: the newest active one.

## Each session

Use the checklist below and one observation sheet per person.

**Before the participant arrives**
- [ ] Laptop charged, on mains power, notifications off (Focus mode), other apps closed.
- [ ] `deploy/pilot/pilot.sh status` shows everything running.
- [ ] A fresh **private browser window** at http://localhost:3000 (so no one else's login
      is remembered). Webcam not covered, in case they opt in.
- [ ] Participant number written on the observation sheet (P01, P02...). **Never** write
      their name on the sheet.
- [ ] Your own account signed out in this window.

**With the participant**
1. Welcome; explain the session with the IRB-approved script. Offer the information sheet.
2. They register with an email they choose and go through consent **on their own**. Don't
   advise them on the optional choices (telemetry, webcam, open data).
3. Think-aloud (first 3–4 participants only): "Please say what you're thinking as you go.
   I can't help with the problems, but tell me if something on screen is unclear." Remind
   them gently if they go quiet for long.
4. During learning, take notes on the observation sheet. Don't help with the problems.
   If they ask how something in the interface works, note the question and answer briefly.
5. After the last questionnaire: the debrief (`docs/study/irb/debriefing.md`) and the
   5-minute interview on the observation sheet.
6. Tell them about the 7-day retention test and how they'll be reminded (as approved).
7. They sign out; close the private window.

**After the session**
- [ ] Finish the observation sheet while it's fresh.
- [ ] `deploy/pilot/pilot.sh backup` (a full copy of the database in `pilot-data/`).
- [ ] Any bug or blocker: write it down with the participant number and time, and fix it
      before the next session if it stopped them.

## The 7-day retention test

The participant signs in again (from any browser, at this laptop, or by appointment). The
retention test opens automatically 7 days after their usability questionnaire.

## After the last participant

1. Export the outcome file and run the pilot report:
   ```
   deploy/pilot/pilot.sh export <pilot id>
   python analysis/pilot.py pilot-data/participants-<pilot id>.csv --out pilot-data/pilot_report.md
   python analysis/primary.py pilot-data/participants-<pilot id>.csv --out pilot-data/dry_run.md
   ```
   (`analysis/requirements.txt` lists the Python packages these need.) The second file
   only checks the analysis code; it is **not** a result.
2. Go through the table in `docs/study/pilot_plan.md` and record the decisions.
3. Stop the pilot study: `deploy/pilot/pilot.sh stop-study <pilot id>`.
4. Then update the preregistration and register it (`docs/study/OSF_SUBMISSION.md`)
   before the main study starts.

## Looking after the data

- `pilot-data/` holds exports and backups. It's private to your user account and ignored
  by git. Backups contain emails and everything else; exports contain no emails or names.
- Keep everything on the encrypted laptop. Copy backups only to storage your IRB approved.
- Stop the app between sessions with `deploy/pilot/pilot.sh down`; the data stays.
- When the retention period ends, or a participant asks: they can delete their own data
  on the "Privacy & data" page, or you can run the retention purge, as in the IRB protocol:
  `deploy/pilot/pilot.sh cli purge --inactive-days 365` (add `--yes` to actually delete).
- To delete the whole pilot database for good: `deploy/pilot/pilot.sh destroy`, and delete
  `pilot-data/` yourself.

---

## Observation sheet (one per participant)

Copy this for each person. No names.

**Participant:** P__  **Date:** ____  **Start:** __:__  **End:** __:__
**Think-aloud:** yes / no  **Webcam opted in:** yes / no / don't know

| Time | Screen / step | What happened (quote if possible) | Problem? (blocker / confusing / minor) |
|---|---|---|---|
| | | | |
| | | | |
| | | | |

**Moments to watch for**
- Consent: did they read it, skim it, ask about anything?
- Pre-test: time taken; any question that confused them (which number)?
- First problem: did they find the editor, Run tests, Submit?
- Suggestions from the tutor (worked example, Parsons, hint): did they notice, accept,
  understand them?
- Effort questions: answered or skipped? Annoyed?
- Load gauge (if shown): did they look at it or mention it?
- Any moment they were stuck for more than 2 minutes: what on screen.
- Questionnaires and post-test: any question they asked about.

**Debrief interview (5 minutes)**
1. What was the most confusing moment?
2. When the tutor suggested something (an example, putting lines in order, a hint), how
   did that feel? Helpful, annoying, didn't notice?
3. Were the questions about mental effort clear? Too often?
4. (If webcam on) Did the camera bother you, or change how you worked?
5. Anything you'd change?

**Notes / bugs:**
