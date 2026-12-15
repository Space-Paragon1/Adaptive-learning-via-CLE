# Preregistration (draft for OSF)

> **Status: draft.** Fill in the bracketed fields, settle the open decisions at the end,
> and submit it on OSF (template: "OSF Preregistration") **before any main-study data
> is collected**. Pilot data must not be analysed for H1 and is not part of the main sample.
> The analysis code it refers to is `analysis/primary.py` at the commit you name below.
> Step-by-step submission guide: `docs/study/OSF_SUBMISSION.md`.

## 1. Study information

**Title.** Load-aware adaptive instruction in an introductory programming tutor: a
randomized controlled trial.

**Authors.** [names, affiliations]

**Research questions.**
- RQ1 (validity, not preregistered as confirmatory): can cognitive load be estimated from
  interaction telemetry and privacy-preserving webcam features? Reported with the
  leave-one-participant-out evaluation in `ml/` and the objective-anchor check.
- **RQ3 (confirmatory):** does instruction that adapts to estimated load and per-skill
  mastery improve learning, compared with a fixed sequence of the same problems?

**Hypotheses.**
- **H1 (primary).** Adjusting for pre-test score, the adaptive arm scores higher on the
  post-test than control.
- H2 (secondary). The adaptive arm has a higher normalized learning gain than control.
- H3 (secondary). The arm difference persists on the delayed retention test
  (time × arm interaction at retention in the mixed model).
- H4 (secondary). The adaptive arm reports lower overall workload (NASA-TLX, raw) after
  the learning phase.

## 2. Design plan

**Type.** Experiment; between-subjects RCT with two arms; participants are blind to arm;
the researchers running sessions are not told arms (the app never shows them).

**Arms** (the experiment config `docs/study/configs/two_arm.json`):
- *Control:* problems in a fixed order of increasing difficulty; no load gauge; the
  instructional policy is off (no worked examples, Parsons problems, walkthroughs or
  hints are offered by the tutor; learners can still open hints and choose a
  "Practice as" view themselves).
- *Adaptive:* the next problem follows the ML load estimate; the rules policy
  (`backend/app/policy.py`) offers worked examples, Parsons problems, subgoal
  walkthroughs, hints or harder problems from load × mastery; load gauge shown.

**Randomization.** Per participant, at the first tutoring session after the pre-test,
by weighted minimisation within pre-test strata (`pretest_low` / `pretest_high`) with
random tie-breaks (`backend/app/experiments.py`). Allocation 1:1.

**Procedure** (enforced in order by the server, `backend/app/study.py`): informed consent
→ pre-test → learning phase ([30] minutes minimum) → NASA-TLX → post-test → SUS →
retention test [7] days later. Pre- and post-test forms (A/B) are counterbalanced;
the retention test uses form C. [2] objective-anchor problem pairs open the learning phase.

## 3. Sampling plan

**Data collection.** [Course / recruitment channel, dates]. No data collection has begun
at the time of registration except a pilot of [8–12] people who are excluded.

**Sample size.** [58] per arm randomized ([116] in total), from the power analysis
(`docs/study/power_analysis.md`): d = .5, two-sided alpha .05, power .80, ANCOVA with
pre-test r = [.5, from the pilot], 15% attrition.

**Stopping rule.** Recruitment stops at [116] randomized participants or on [date],
whichever comes first. No interim analyses of the outcome.

## 4. Variables

**Manipulated.** Arm (control, adaptive).

**Measured.**
- *Pre-, post-, retention test:* 12 code-tracing items per form, scored as the fraction
  correct (`backend/app/study_instruments.py`).
- *Normalized change* (Marx & Cummings, 2007) from pre- to post-test.
- *NASA-TLX* (raw, six subscales, 0–100) after the learning phase.
- *SUS* (Brooke, 1996).
- *Process measures* (exploratory): submissions, correct submissions, time in the
  learning phase, policy decisions and acceptances, estimated load, Paas effort ratings.

## 5. Analysis plan

All analyses are run by `analysis/primary.py` on the de-identified export
`GET /experiments/{id}/participants.csv`.

**H1.** OLS: `posttest ~ arm + pretest_c` (pre-test centred; control is the reference).
Two-sided test of the arm coefficient at alpha = .05. Reported: the difference in
fraction correct with its 95% CI, p, and d = coefficient / pooled post-test SD.

**H2.** Welch t-test of normalized change, adaptive vs control; Hedges' g with a 95% CI.

**H3.** Linear mixed model on all test occasions, `score ~ time * arm + (1 | participant)`,
REML; the time[retention] × arm term.

**H4.** Welch t-test of raw TLX, adaptive vs control; Hedges' g with a 95% CI.

**Inference criteria.** H1 is the single confirmatory test (alpha = .05). H2–H4 are
secondary and reported with CIs without a correction; they are not used to claim an effect
if H1 is not supported.

**Data exclusion.** Participants are analysed in the arm they were assigned
(intention to treat). Excluded: people who did not consent, staff accounts, and pilot
participants. A participant who finished the post-test in under [2] minutes, or answered
every item with the same option, is excluded from H1 [decide]; all exclusions are reported.

**Missing data.** H1 and H2 use complete cases (pre- and post-test). Attrition is reported
by arm, with the overall and differential attrition checked against the What Works
Clearinghouse attrition boundary. As a sensitivity analysis, H1 is re-run with multiple
imputation (20 imputations, by arm and pre-test). The mixed model (H3) uses every
available occasion.

**Assumption checks.** Residual plots for H1; if the arm × pre-test interaction is
significant at .05, it is reported and the arm effect is described at the pre-test mean.

**Exploratory analyses** (labelled as such): load-model validity against Paas ratings and
the objective anchor; policy decisions and acceptance by arm; per-skill mastery;
off-policy value estimates (`GET /analytics/policy`); effects by pre-test stratum.

## 6. Other

**Open decisions before submitting.**
- Two arms (recommended) or three (adds `heuristic`; needs about 70 per arm).
- Test length: settled at 12 items per form (6 gave a simulated KR-20 of about .55;
  12 give about .70). Revisit only if the pilot flags items.
- Learning-phase length and retention delay.

**References.**
Brooke, J. (1996). SUS: A "quick and dirty" usability scale. In *Usability Evaluation in
Industry*. Taylor & Francis.
Hart, S. G., & Staveland, L. E. (1988). Development of NASA-TLX. *Advances in Psychology*, 52, 139–183.
Marx, J. D., & Cummings, K. (2007). Normalized change. *American Journal of Physics*, 75(1), 87–91.
Paas, F. (1992). Training strategies for attaining transfer of problem-solving skill in
statistics: A cognitive-load approach. *Journal of Educational Psychology*, 84(4), 429–434.
