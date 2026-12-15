# Pilot plan

**Goal.** Before the main study: find usability problems, check the instruments, and get
the numbers the power analysis assumes. 8–12 people from the target population, run
under IRB approval, **excluded from the main study's analysis**.

## Setup

1. Create a pilot experiment with the main study's config (`docs/study/power_analysis.md`),
   named so it can't be confused with the main study, e.g. `pilot-2027-01`.
2. Run each session with an observer (think-aloud for the first 3–4 people), then a
   5-minute debrief: what was confusing, what did the suggestions feel like, did the
   webcam bother you.
3. Afterwards, download `GET /experiments/{id}/participants.csv` and run

   ```bash
   python analysis/pilot.py participants.csv --out pilot_report.md
   python analysis/primary.py participants.csv --out dry_run.md   # code check only, not a result
   ```

## What to check, and what to do about it

| Check | Source | Action if it fails |
|---|---|---|
| Everyone gets through the flow; no one is stuck | Funnel in `pilot.py`, observer notes | Fix the UX before the main study |
| Pre-test not at floor or ceiling (< 15% scoring 0 or 12/12) | `pilot.py` | Replace items |
| Items with difficulty < .20 or > .90, or item-rest r < .20 | `pilot.py` flagged items | Revise the item in all three forms; re-check the answer key test |
| Forms A and B equivalent (similar pre-test means) | `pilot.py` form equivalence | Revise the harder form |
| KR-20 of each test | `pilot.py` | Below .6: replace the flagged items (the tests already have 12 items per form) |
| Pre/post correlation r | `primary.py` dry run, or a correlation of the two columns | Re-run `analysis/power.py` with it and update the preregistration |
| Learning-phase time | `pilot.py` median | Set `learning_minutes` |
| Policy suggestions appear and are understood | `GET /analytics/policy`, debrief | Adjust wording in `frontend/src/lib/policyMoves.ts` |
| Load estimates vary across people and problems | Researcher dashboard heatmap | If flat, check telemetry consent rates and the webcam feature quality |
| Effort probes answered, not skipped | Dashboard | Change their frequency |
| SUS ≥ 68 (average usability) | `pilot.py` | Fix the worst-rated screens |

## Output

A short pilot report: the changes made, the revised instruments (with a new content version
if items changed), r and attrition for the power analysis, and a note that the pilot data
was not used for the hypotheses. Then finalize and submit the preregistration.
