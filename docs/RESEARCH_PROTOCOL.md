# Research Protocol: Adaptive Learning via Cognitive Load Estimation

This is the overview. The detailed, current documents are in `docs/study/`:

| Document | What it is |
|---|---|
| [`study/power_analysis.md`](study/power_analysis.md) | Sample size, and the recommendation to run two arms |
| [`study/preregistration.md`](study/preregistration.md) | Draft OSF preregistration: hypotheses, analysis plan, exclusions |
| [`study/irb_protocol.md`](study/irb_protocol.md) | Draft IRB sections: data inventory, protection, retention, risks |
| [`study/pilot_plan.md`](study/pilot_plan.md) | What the pilot checks and how |

The analyses are code, in `analysis/` (tested in CI): `power.py`, `primary.py` (the
preregistered analysis), `pilot.py` (instrument check) and `simulate.py` (synthetic data
for dry runs).

## 1. Research questions

1. **RQ1.** Can cognitive load be estimated from interaction telemetry and privacy-preserving
   webcam features during programming practice? (Leave-one-participant-out evaluation
   against Paas effort ratings, a telemetry-only vs webcam ablation, and an objective anchor:
   do estimates separate known-hard from known-easy problems?)
2. **RQ2.** Which signals carry the estimate? (Ablation and SHAP, `ml/`.)
3. **RQ3.** Does instruction that adapts to estimated load and per-skill mastery improve
   learning compared with a fixed sequence? (The RCT; confirmatory.)

## 2. Design

Between-subjects RCT, randomized per participant by stratified minimisation on pre-test
band. **Recommended: two arms** (`study/power_analysis.md`):

| Arm | Sequencing | Instructional policy | Load gauge |
|---|---|---|---|
| Control | Fixed order of increasing difficulty | Off | Hidden |
| Adaptive | ML load estimate | Load × mastery rules: worked example, Parsons, subgoals, hint, harder | Shown |

About 58 randomized per arm to detect d = .5 (ANCOVA, pre/post r = .5, 15% attrition).

## 3. Procedure

Enforced in order by the server (`backend/app/study.py`): consent (telemetry and webcam
optional and separate) → pre-test (6 code-tracing items, forms A/B counterbalanced) →
learning phase (minimum time set in the experiment config; objective-anchor problem pairs
first; Paas 1–9 effort prompts every few minutes) → NASA-TLX → post-test → SUS → retention
test (form C) after the configured delay.

## 4. Measures

- **Primary outcome:** post-test score adjusted for pre-test.
- **Secondary:** normalized change (Marx & Cummings, 2007); retention; raw NASA-TLX; SUS.
- **Process (exploratory):** submissions, policy decisions and acceptance, item types used,
  per-skill mastery, estimated load, effort ratings.
- **Load-model inputs:** telemetry counts and timings (no keystroke content) and, with
  consent, webcam features computed in the browser (no images leave the device).

## 5. Analysis

Preregistered (`study/preregistration.md`, run by `analysis/primary.py`):
H1 ANCOVA `posttest ~ arm + pretest`; secondary: normalized gain and TLX (Welch t, Hedges'
g), a mixed model over pre/post/retention with random intercepts per participant, and a
multiple-imputation sensitivity analysis. Load-model validity (RQ1, RQ2) is evaluated with
`ml/train.py` (leave-one-participant-out, bootstrap CIs) and `GET /analytics/anchor`.

## 6. Ethics and data

See `study/irb_protocol.md`. No data collection before IRB approval. Participants can
export or delete their data at any time; data is deleted 12 months after the study
(`python -m app.cli purge`).

## 7. Limitations

- Paas ratings are a subjective proxy for load, and probing itself may interrupt work.
- Webcam features are noisy and depend on lighting and hardware; many people decline them.
- A single learning session shows short-term effects only.
- JavaScript problems only; 12-item tests (simulated KR-20 about .70; the pilot measures the real value).

## 8. References

- Brooke, J. (1996). SUS: A "quick and dirty" usability scale. In *Usability Evaluation in Industry*. Taylor & Francis.
- Hart, S. G., & Staveland, L. E. (1988). Development of NASA-TLX. *Advances in Psychology*, 52, 139–183.
- Marx, J. D., & Cummings, K. (2007). Normalized change. *American Journal of Physics*, 75(1), 87–91.
- Paas, F. (1992). Training strategies for attaining transfer of problem-solving skill in statistics: A cognitive-load approach. *Journal of Educational Psychology*, 84(4), 429–434.
- Sweller, J. (1988). Cognitive load during problem solving. *Cognitive Science*, 12(2), 257–285.
