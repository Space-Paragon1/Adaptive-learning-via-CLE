# Load-Aware Adaptive Instruction for Novice Programmers: Validating a Privacy-Preserving Cognitive-Load Estimator and Testing It in a Randomized Trial

<!--
DRAFT. The system and method sections describe the software in this repository and the
preregistered plan (docs/study/preregistration.md). Every number in Results is a slot in double braces,
filled by `python analysis/paper.py` from the analysis outputs (see docs/paper/README.md).
Never type a result in by hand. Text in [square brackets] is for the authors to write
or decide; [DECIDE] marks the open choices from the preregistration. Pick a venue
(L@S, AIED, EDM or SIGCSE TS) before cutting to its page limit.
-->

**Authors.** [names, affiliations, emails]

## Abstract

Cognitive load theory predicts that instruction helps most when it matches the learner's
current load and prior knowledge, yet programming tutors rarely know either. We built an
open-source tutor that estimates load every few seconds from interaction telemetry and,
optionally, from privacy-preserving webcam features computed in the browser. It uses the
estimate, with per-skill mastery, to choose instructional moves: worked examples, Parsons
problems, subgoal walkthroughs, hints, or harder problems.

In Study 1 ({{model.participants}} learners, {{model.labels}} effort ratings), the
estimator predicted self-reported effort out of sample ({{model.scheme}}; MAE {{model.mae}},
r = {{model.r}}). Its estimates were higher on difficulty-manipulated anchor problems than on
matched easy ones (d_z = {{anchor.load.dz}}). Adding webcam features changed MAE by
{{ablation.webcam_mae_gain}}.

In Study 2, a preregistered randomized trial (N = {{n.randomized}}), the adaptive tutor was
compared with a fixed sequence of the same problems. Adjusting for the pre-test, post-test
scores differed by {{h1.estimate}} (d = {{h1.d}}, p {{h1.p}}), so H1 was {{h1.supported}}.

[One sentence on what this means.] Code, de-identified data and the trained model are
openly available.

## 1 Introduction

[Motivation, 2–3 paragraphs.]

- Novices in introductory programming face high intrinsic load. Instruction that helps
  novices (worked examples, completion problems) can hinder more knowledgeable learners
  (the expertise reversal effect).
- Adapting to load requires measuring it during learning. Questionnaires interrupt;
  physiological sensors don't scale to a classroom. Interaction logs and commodity webcams
  might, but their validity is rarely checked against an objective manipulation, and
  webcams raise privacy concerns.
- Few adaptive tutors are evaluated in randomized trials with preregistered outcomes.

**Contributions.**

1. An open-source tutor that estimates cognitive load from telemetry and in-browser
   webcam features (no video leaves the device), with an on-device mode in which no camera
   data leaves the device at all.
2. A validity study of the estimator, using three kinds of evidence: participant-independent
   prediction of self-reported effort, an objective difficulty manipulation (anchor
   problems), and an ablation of what the webcam adds.
3. A preregistered randomized trial of load- and mastery-aware instruction against a fixed
   sequence.
4. An open dataset, model card, and reproducible analysis.

## 2 Related work

[To write; areas and anchor references below.]

- **Cognitive load theory and its measurement.** Sweller (1988); the Paas (1992)
  mental-effort scale; NASA-TLX (Hart & Staveland, 1988); Leppink et al. (2013) for
  intrinsic, extraneous and germane load.
- **Instructional designs for novice programmers.** Worked examples and fading; completion
  problems; Parsons problems (Parsons & Haden, 2006); subgoal labels (Morrison, Margulieux &
  Guzdial, 2015); expertise reversal (Kalyuga et al., 2003).
- **Detecting load or affect from logs and cameras.** Keystroke and interaction features;
  webcam gaze and blink estimates. [Survey and position against them.]
- **Adaptive sequencing and bandits in education.** Mastery learning; contextual bandits
  with logged propensities for off-policy evaluation.

## 3 System

The tutor is a web application: a Next.js frontend, a FastAPI backend, and a sandboxed code
runner. Learners write small functions in JavaScript or Python. Visible tests run in the
browser; hidden tests run in an isolated container. The problem bank holds 105 items over 12
skills with a prerequisite graph. Each item can be presented in five ways: as a full problem,
a worked example, a subgoal walkthrough, a completion (faded) problem, or a Parsons problem.

**Telemetry.** A versioned event schema records summaries, never raw keystrokes. These are
typing rhythm (pause statistics, deletions), edit-distance progress, runs and their outcomes,
error types, hint use, idle time, tab switches and re-reading of the problem statement.

**Webcam features (optional).** MediaPipe Face Landmarker runs in the browser. Only seven
numbers per interval are kept: face presence, gaze on screen, gaze dispersion, blink rate,
head motion, look-away events, and frame rate. No images or landmarks are stored or sent. In
*on-device mode*, the load model itself runs in the browser and the server refuses camera
data for the session. Learners can contribute two clipped, noised calibration parameters to
a shared calibration (federated, k ≥ 5).

**Load estimator.** Every estimate uses features from the last 10 s, with 60 s and 180 s
context. Each feature is z-scored against the learner's own baseline (145 features in all).
Gradient boosting, random forests and ridge regression are trained on in-the-moment Paas
ratings collected by experience sampling. The model with the lowest participant-independent
MAE is deployed; a new model runs in shadow mode before promotion. The score (0–1) is banded
LOW, MED or HIGH.

**Learner model.** Per-skill Elo ratings update after each graded submission. Secondary
skills move half as far, and the evidence is discounted when instructional support was used.

**Instructional policy.** The policy's context is (load band, mastery band of the item's
main skill). Explicit rules map each context to a set of allowed moves. For example, HIGH
load with low mastery leads to a worked example or a Parsons problem; LOW load with high
mastery leads to a harder item. A Thompson-sampling bandit can choose within the rules'
moves, and every decision is logged with its propensity. Suggestions are offers that the
learner may decline.

## 4 Study 1: Validity of the load estimator

### 4.1 Method

**Participants.** [Who, where, N]. Learners consented to telemetry, and separately to
webcam features [DECIDE: webcam share].

**Labels.** Paas (1992) ratings (1–9) were collected by experience sampling every [k]
minutes and after each solved problem. Prompts were skippable and auto-dismissed if
ignored. Each rating was matched to the feature window that ended when the prompt
appeared.

**Objective anchor.** At the start of the learning phase, each learner solved [2] pairs of
problems that differ only in difficulty (easy vs hard isomorphs), in random order.

**Evaluation.** All metrics are participant-independent ({{model.scheme}}), with 95%
participant-bootstrap intervals: MAE on the rating scale, Pearson r, AUC for high vs low
effort, and expected calibration error. The ablations compare telemetry-only features with
telemetry plus webcam, and 10 s raw features with the multi-scale, baseline-z-scored set.

### 4.2 Results

The best model ({{model.best}}) predicted held-out learners' effort ratings with
MAE = {{model.mae}} [{{model.mae_ci_low}}, {{model.mae_ci_high}}],
r = {{model.r}} [{{model.r_ci_low}}, {{model.r_ci_high}}],
AUC = {{model.auc}} [{{model.auc_ci_low}}, {{model.auc_ci_high}}] and
ECE = {{model.ece}} [{{model.ece_ci_low}}, {{model.ece_ci_high}}].

**Table 1.** Participant-independent performance of the best model by feature set.

| Feature set | MAE | r | AUC | ECE |
|---|---|---|---|---|
| Telemetry + webcam, multi-scale | {{ablation.all.mae}} | {{ablation.all.r}} | {{ablation.all.auc}} | {{ablation.all.ece}} |
| Telemetry only | {{ablation.telemetry_only.mae}} | {{ablation.telemetry_only.r}} | {{ablation.telemetry_only.auc}} | {{ablation.telemetry_only.ece}} |
| 10 s raw features | {{ablation.raw_10s.mae}} | {{ablation.raw_10s.r}} | {{ablation.raw_10s.auc}} | {{ablation.raw_10s.ece}} |

Removing the webcam features changed MAE by {{ablation.webcam_mae_gain}}. Removing the
multi-scale, baseline-z-scored features changed it by {{ablation.multiscale_mae_gain}}.

**Anchor.** Across {{anchor.participants}} learners, the estimated load was higher on the
hard isomorph than on the easy one by {{anchor.load.mean_diff}} on the 0–1 scale
(d_z = {{anchor.load.dz}}, p {{anchor.load.p}}). It was higher for {{anchor.load.share}} of
learners, and trial-level AUC was {{anchor.load.auc}}. Self-reported effort showed the same
contrast with d_z = {{anchor.self.dz}} (p {{anchor.self.p}}).

[Top features from the SHAP summary; subgroup results by pre-test stratum and webcam use.]

## 5 Study 2: Randomized controlled trial

### 5.1 Method

The design, hypotheses and analysis were preregistered on OSF ([link], [date]) before data
collection.

**Design.** A between-subjects RCT with two arms; participants were blind to their arm.

- *Control* worked through the same problems in a fixed order of increasing difficulty,
  without the load gauge or the tutor's instructional offers. Hints and alternative views
  remained available on request.
- *Adaptive* chose the next problem from the ML load estimate, offered moves from the
  load × mastery rules, and showed the load gauge.

Assignment was per participant, by weighted minimisation within pre-test strata with
random tie-breaks (1:1).

**Procedure.** The server enforced the order: informed consent, pre-test, a learning phase
of at least [30] minutes, NASA-TLX, post-test, the System Usability Scale, and a retention
test [7] days later. Pre- and post-test forms (A/B) were counterbalanced; the retention test
used form C.

**Measures.**

- Tests: 12 code-tracing items per form, scored as the fraction correct.
- Normalized change (Marx & Cummings, 2007).
- Raw NASA-TLX.
- SUS (Brooke, 1996).

**Sample size.** We planned [58] per arm for d = .5 (α = .05, power .80, ANCOVA with
pre/post r = .5, 15% attrition).

**Analysis.**

- H1: OLS `posttest ~ arm + pretest_c`.
- H2: a Welch test of normalized change, with Hedges' g.
- H3: a mixed model `score ~ time × arm + (1 | participant)`.
- H4: a Welch test of TLX.
- Sensitivity: H1 with multiple imputation (20 imputations).

Analyses were intention to treat. All were run by `analysis/primary.py` on the
de-identified export.

### 5.2 Results

**Participants and attrition.** {{n.randomized}} participants were randomized and
{{n.complete}} completed both tests. Attrition was {{attrition.arm}} in the adaptive arm
and {{attrition.control}} in control: {{attrition.overall}} overall and
{{attrition.differential}} differential. [Within / outside] the What Works Clearinghouse
boundary. [CONSORT diagram; balance on the pre-test.]

**H1 (primary).** Adjusting for the pre-test, the adaptive arm's post-test score differed
from control's by {{h1.estimate}} ({{h1.ci_level}} CI [{{h1.ci_low}}, {{h1.ci_high}}],
p {{h1.p}}, d = {{h1.d}}). H1 is {{h1.supported}}. With missing post-tests imputed
({{h1_mi.imputed}} imputed), the estimate was {{h1_mi.estimate}} (p {{h1_mi.p}}).

**H2.** Normalized change was {{gain.mean}} in the adaptive arm and {{gain.control_mean}} in
control (g = {{gain.g}}, 95% CI [{{gain.g_ci_low}}, {{gain.g_ci_high}}], p {{gain.p}}).

**H3.** In the mixed model, the arm × time interaction was {{h3.post.estimate}} at post-test
(p {{h3.post.p}}) and {{h3.retention.estimate}} at retention (p {{h3.retention.p}}).

**H4.** Raw TLX was {{tlx.mean}} in the adaptive arm and {{tlx.control_mean}} in control
(g = {{tlx.g}}, 95% CI [{{tlx.g_ci_low}}, {{tlx.g_ci_high}}], p {{tlx.p}}).

**Exploratory.** [Labelled as exploratory:

- policy decisions and acceptance rates by context;
- off-policy value estimates;
- effects by pre-test stratum;
- process measures (submissions, time on task, load trajectories).]

## 6 Discussion

[What the validity evidence supports, and what it doesn't. Whether adaptation helped,
for whom, and at what cost in load. How the result relates to expertise reversal. What the
webcam ablation implies for privacy: if telemetry alone is nearly as good, the camera is
not worth its intrusion.]

## 7 Limitations

- Self-reported effort is the training label, so the estimator inherits its biases. The
  anchor is a partial check.
- Single institution and course; [N]; short exposure.
- Twelve-item tests have modest reliability. [Report KR-20.]
- Learners who use screen readers, switch access or dictation interact differently and
  may be mis-estimated. The tutor stays usable, but the estimates are not validated for them.
- The adaptive arm bundles several changes (sequencing, instructional moves, the gauge).
  The trial tests the package, not each part.

## 8 Ethics and data

The study was approved by [IRB, protocol number]. Participation was voluntary, with
separate opt-ins for telemetry, webcam features and open-data sharing. Learners could
download or delete their data at any time. No video left the learner's device. The released
dataset includes only learners who opted in, under per-release random codes, with no
names, emails, code or dates (datasheet: Gebru et al., 2021). The model is documented with
a model card (Mitchell et al., 2019).

[If the AI tutor arm was used: describe the disclosure in consent and the logging.]

## 9 Open science

- Code: [repository URL], tag `prereg-v1` for the preregistered analysis (see `docs/study/OSF_SUBMISSION.md`).
- Preregistration: [OSF link].
- Dataset and datasheet: [DOI].
- Model card: `docs/open_science/MODEL_CARD.md`.
- Instruments (supplementary material): `docs/study/irb/instruments.md`, every test item
  and questionnaire as participants saw them, generated from the code.
- Reproduction: `ml/reproduce.py` (Study 1), `analysis/primary.py` (Study 2), and
  `analysis/paper.py` (this manuscript's numbers).

## References

Brooke, J. (1996). SUS: A "quick and dirty" usability scale. In P. W. Jordan et al. (Eds.),
*Usability Evaluation in Industry* (pp. 189–194). Taylor & Francis.

Gebru, T., Morgenstern, J., Vecchione, B., Vaughan, J. W., Wallach, H., Daumé III, H., &
Crawford, K. (2021). Datasheets for datasets. *Communications of the ACM*, 64(12), 86–92.

Hart, S. G., & Staveland, L. E. (1988). Development of NASA-TLX (Task Load Index): Results of
empirical and theoretical research. *Advances in Psychology*, 52, 139–183.

Kalyuga, S., Ayres, P., Chandler, P., & Sweller, J. (2003). The expertise reversal effect.
*Educational Psychologist*, 38(1), 23–31.

Leppink, J., Paas, F., Van der Vleuten, C. P. M., Van Gog, T., & Van Merriënboer, J. J. G.
(2013). Development of an instrument for measuring different types of cognitive load.
*Behavior Research Methods*, 45(4), 1058–1072.

Marx, J. D., & Cummings, K. (2007). Normalized change. *American Journal of Physics*, 75(1),
87–91.

Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E.,
Raji, I. D., & Gebru, T. (2019). Model cards for model reporting. In *Proceedings of FAT\**
(pp. 220–229).

Morrison, B. B., Margulieux, L. E., & Guzdial, M. (2015). Subgoals, context, and worked
examples in learning computing problem solving. In *Proceedings of ICER* (pp. 21–29).

Paas, F. (1992). Training strategies for attaining transfer of problem-solving skill in
statistics: A cognitive-load approach. *Journal of Educational Psychology*, 84(4), 429–434.

Parsons, D., & Haden, P. (2006). Parson's programming puzzles: A fun and effective learning
tool for first programming courses. In *Proceedings of ACE* (pp. 157–163).

Sweller, J. (1988). Cognitive load during problem solving: Effects on learning. *Cognitive
Science*, 12(2), 257–285.

[Check every reference against the original before submission.]
