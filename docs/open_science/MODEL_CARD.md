# Model card: cognitive-load estimator

This follows Mitchell et al., *Model Cards for Model Reporting* (FAT* 2019). Items marked
**[from run]** come from the training report of the model version being described
(`ml/artifacts/models/<version>/evaluation_report.json`). They must be copied from there, never estimated.

**Status:** no model trained on real participants exists yet. The tutor currently serves the
transparent **heuristic** (`backend/app/ml_inference.py`). Any model trained on synthetic data is
marked `reportable: false` and cannot be promoted.

## Model details

- **What it does.** Estimates a learner's current cognitive load (0–1) from the last 10 s of
  interaction, with 60 s and 180 s context and per-person baseline z-scores. The score is banded as
  LOW < 0.33 ≤ MED < 0.66 ≤ HIGH.
- **Candidates.** Gradient boosting, random forest and ridge on 145 window features. A small temporal
  CNN on 3-minute sequences is reported but not deployed (`ml/train.py`, `ml/temporal.py`). The
  model with the lowest cross-validated MAE is deployed.
- **Version.** [from run]: version id, date, training-data hash. Each estimate the tutor logs
  records the version that made it.
- **Deployment.** A new model first runs as a *shadow*: it is logged next to production but not
  served. An admin promotes it (`POST /admin/models/<version>/promote`).

## Intended use

- **Intended.**
  - Choosing low-stakes instructional moves, such as offering a worked example, a hint or an easier
    item.
  - Class-level hotspot reports for instructors (aggregates of at least 5 learners).
  - Research on load estimation.
- **Not intended.**
  - Grading, proctoring or attention or emotion monitoring.
  - Any decision about a person beyond what to show them next in the tutor.
  - Use outside novice programming practice without re-validation.

## Factors

The following may change accuracy. Report results by subgroup where the data allows:

- **Prior knowledge.** This is the pretest stratum.
- **Webcam on or off.** The telemetry-only ablation is the reference.
- **Typing style and speed.** Per-person baseline z-scoring is meant to absorb this.
- **Accessibility needs.** Screen readers, switch access or dictation change interaction timing.
  Such learners may be mis-estimated. The tutor stays fully usable, and the load gauge can be
  ignored.
- **Device and camera quality, lighting and glasses.** These affect the webcam features.

## Metrics

All metrics are participant-independent: leave-one-participant-out, or grouped 10-fold above 40
people. Each has a 95% participant-bootstrap interval (`ml/evaluation.py`).

- MAE on the 1–7 effort scale.
- Pearson r.
- AUC for high vs low effort.
- Expected calibration error.

## Evaluation and training data

- **Data.** Self-reported effort (Paas and slider) with the features at that moment. This is the
  `windows.csv` of the open release, for opted-in participants (`docs/open_science/DATASHEET.md`).
- **Results.** [from run]: the tables printed by `ml/train.py` and by `ml/reproduce.py RELEASE_DIR`,
  including the ablations (telemetry only vs plus webcam; 10 s raw vs multi-scale z-scored).
- **Top features.** [from run]: SHAP summary for tree models.

## Ethical considerations

- **Labels are subjective.** The model learns to predict what people *say* about their effort. It
  inherits any biases in how different people rate themselves.
- **Webcam.** Only aggregate numbers are used, computed in the browser. Video never leaves the
  device. The webcam is optional and off by default. The telemetry-only ablation shows what the
  webcam adds.
- **Feedback loops.** Adapting to the estimate changes what the learner does, which changes the
  next estimate. The policy logs propensities, so its effect can be checked off-policy
  (`GET /analytics/policy`).
- **Transparency.** Learners see their load gauge and can ignore any suggestion. Suggestions are
  offers, not forced changes.

## Caveats and recommendations

- Re-validate before using the model in another course, language or population.
- Prefer class-level aggregates to individual estimates. Individual 10-second estimates are noisy.
- Report numbers only from models trained on real data (`reportable: true`).
