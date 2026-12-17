# Datasheet: Adaptive Load Tutor open dataset

This follows the questions in Gebru et al., *Datasheets for Datasets* (Communications of the ACM,
2021). It is copied into every release by `python -m app.cli release --out DIR`.

Items marked **[at release]** depend on the data collected and must be filled in for each release.
**No real-participant release exists yet.** The tooling and this document are ready for the first one.

## Motivation

- **Purpose.** To let others check and extend the Adaptive Load Tutor study:
  - whether interaction telemetry (and, optionally, webcam-derived numbers) can estimate novice
    programmers' cognitive load;
  - whether adapting instruction to that estimate improves learning.
- **Creators and funding.** [at release]

## Composition

Each release holds only participants who chose the optional consent item *"Include my
de-identified data in an open research dataset"* (consent version `2026-12-v2` or later; `2026-12-v3` adds the AI tutor disclosure, `2026-12-v4` the choice to keep webcam data on the device). They
must also be students who agreed to take part.

| File | One row per | Contents |
|---|---|---|
| `sessions.csv` | tutoring session | session code, participant code, session number for that participant |
| `events.csv` | interaction event | session code, ms since session start, event name, allow-listed payload (JSON) |
| `webcam.csv` | webcam summary (~every few s) | face present, gaze on screen, gaze dispersion, blink rate, head motion, away events, tracking quality |
| `submissions.csv` | graded submission | item id and version, item type (full / worked / faded / Parsons…), correct, visible and hidden tests passed |
| `windows.csv` | self-report of effort | the load model's 145 input features at that moment, effort (0–1) and effort label (1–7) |
| `participants.csv` | participant × experiment | arm, stratum, pre/post-test form, score and item correctness, normalized gain, SUS, NASA-TLX, minutes, submissions |
| `MANIFEST.json` | — | counts, columns, SHA-256 of each file, consent and event-schema versions |

- **Instances.** [at release]: participants, sessions, events and labels (from `MANIFEST.json`).
- **Sample.** This is a convenience sample of people who used the tutor and opted in, not a random
  sample of learners. Opting in may be related to motivation or comfort with data collection.
- **Labels.**
  - Effort is self-reported: Paas 9-point mental-effort probes and a 7-point slider, pooled onto
    one 0–1 scale (`backend/app/labels.py`).
  - These are subjective ratings, not ground truth. Their own reliability limits any model trained
    on them.
- **Missing data.**
  - Webcam files and features are present only for people who allowed the webcam. Otherwise the
    `windows.csv` webcam columns are empty.
  - Telemetry files are present only for people who allowed telemetry.
  - Tests and surveys are empty when a step wasn't completed.
- **Relationships.** `session` links `events`, `webcam` and `submissions` to `sessions`, and
  `sessions` links to `participant`.
- **Splits.** None are recommended. Evaluate participant-independently (leave-one-participant-out),
  because rows from one person are not independent.
- **Confidential or sensitive data.** None by design (see De-identification). Webcam numbers are
  aggregates computed in the browser; no images or video were ever collected.

## Collection process

- **How.**
  - The browser logs interaction events: counts and timings, never keystrokes or code text.
  - The browser computes webcam numbers with MediaPipe Face Landmarker.
  - The server grades submissions.
  - Pre/post tests and surveys are part of the study flow (`docs/study/`).
- **Who and when.** [at release]: recruitment, compensation, collection period. Dates are not in the data.
- **Ethics review.** [at release]: IRB/ethics board and approval number (`docs/study/irb_protocol.md`).
- **Consent.** Participants saw the consent text in `backend/app/consent.py` and chose each optional
  item separately. Withdrawing open-data consent before a release excludes the person from it.

## Preprocessing and de-identification

`backend/app/open_data.py` does the following:

- **Codes.** Participant and session codes come from a random salt made for each release and then
  discarded. They cannot be linked to accounts, to the study's analysis export, or across releases.
- **Removed.** Email, display name, user id, submitted code, IP addresses and all dates.
- **Times.** Times are milliseconds since the start of each session.
- **Event payloads.** Only allow-listed fields are kept: counts, timings, flags, item ids and closed
  vocabularies such as error type.
- **Size.** A release needs at least 5 participants.
- **Residual risk.** Interaction timing can, in principle, carry a behavioural signature. Do not try
  to re-identify anyone or link this data to other sources.

The features in `windows.csv` come from the same code that serves live estimates
(`backend/app/load_features.py`), so a model trained here sees what the deployed model sees.

## Uses

- **Intended.**
  - Reproducing the reported load-model evaluation (`ml/reproduce.ipynb`).
  - Comparing load-estimation methods.
  - Secondary analyses of learning with worked examples, faded examples and Parsons problems.
- **Not intended.**
  - High-stakes decisions about individuals, such as grading, admission, hiring or surveillance.
  - Emotion or attention monitoring.
  - Re-identification.
  - Training models applied to populations very different from novice programmers using this tutor.

## Distribution and maintenance

- **Where and licence.** [at release]: repository/DOI and licence (e.g. CC BY 4.0 for the data).
- **Errata and updates.** Each release has its own manifest. A later release is a new dataset with
  new codes.
- **Withdrawal.** A participant can withdraw before any future release. Copies already published
  cannot be recalled; the consent text says so.
- **Contact.** [at release]
