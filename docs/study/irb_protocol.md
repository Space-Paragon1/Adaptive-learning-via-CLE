# IRB protocol: data and risk sections (draft)

> **Status: draft for the IRB application.** It describes what the software in this
> repository does, and every statement can be checked against the code it names. Your IRB's
> own form, the PI's details, recruitment wording and any course-specific rules (extra
> credit, instructor access) must be added by the research team. **No real participant data
> may be collected until the IRB has approved the study.** The rest of the submission
> (recruitment texts, debriefing sheet, printable instruments, a guide to the form) is in
> `docs/study/irb/`.

## 1. Procedures involving participants

Participants use a web-based programming tutor for one session of about [60–75] minutes,
plus an optional [10]-minute retention test [7] days later. In order, enforced by the server
(`backend/app/study.py`): informed consent → 12-item code-tracing pre-test → tutoring
([30] minutes minimum) → NASA-TLX workload questionnaire → post-test → System Usability
Scale → retention test. During tutoring they write small JavaScript functions; every few
minutes they may be asked "How much mental effort did you invest?" (1–9; skippable).

There is no deception. Participants are assigned at random to one of two versions of the
tutor; both teach the same problems. They are not told which version they have. If a study
includes the AI tutor arm (`docs/LLM_TUTOR.md`), the consent form says that some versions
offer AI-written hints and what is sent to the model provider.

## 2. Consent

The consent screen (`backend/app/consent.py`, version `2026-12-v3`) is shown before
anything is recorded and must be accepted (18+ confirmation and agreement). Telemetry and
webcam processing are **separate, optional** choices, off by default; the tutor and the
study work with both off. Consent is versioned: if the text changes, participants are asked
again. Every consent decision is stored with its version and time (`consent_records`).
The webcam can be switched off at any moment in the tutor.

## 3. Data collected

| Data | When | Stored in | Notes |
|---|---|---|---|
| Email, display name, password hash (bcrypt) | Registration | `users` | For login only; never in research exports |
| Consent decisions | Consent screen | `consent_records` | Version, choices, time |
| Interaction telemetry: typing rhythm summaries, edit-distance progress, runs, errors (type only), hints opened, idle time, tab switches, re-reading the problem | Tutoring, **only with telemetry consent** | `events` | 17 event types, payloads validated against `backend/app/event_schema.py`. Individual keystrokes or keys are **not** recorded |
| Webcam **features**: face present, gaze on screen, gaze dispersion, blink rate, head motion, away events, frame rate | Tutoring, **only with webcam consent** | `webcam_features` | Computed in the browser (MediaPipe); **no images, video or face landmarks leave the device** |
| Submitted code and test results | Each submission | `submissions` | Needed to grade; could contain anything the participant types |
| Effort ratings (Paas 1–9) | Prompts during tutoring | `effort_probes`, `effort_labels` | |
| Test answers and scores, TLX, SUS | Study steps | `study_steps` | |
| Load estimates, instructional decisions, items shown, per-skill mastery | Tutoring | `load_predictions`, `policy_decisions`, `item_presentations`, `skill_mastery` | Derived by the system |
| Arm assignment and exposures | Tutoring | `experiment_assignments`, `experiment_exposures` | |
| AI tutor turns: the code, error output and optional question sent, the model's reply, what was shown, the guardrail outcome, the helpful rating | Tutoring, **only in the AI tutor arm and only when the participant asks** | `tutor_responses` | Code, error and question are sent to the model provider (Anthropic) to generate the reply; no name, email or account id is sent. Not part of open-data releases |

Nothing is collected from participants who decline both optional choices beyond what the
tutor and the tests need (account, submissions, test answers, questionnaires).

## 4. Confidentiality and data protection

- **Access.** Research data is served only to accounts with the researcher or admin role
  (`backend/app/auth.py`); learners can see only their own data; roles are granted by an
  admin. Sessions belong to their user; requests for anyone else's session get 404.
- **Transport and authentication.** HTTPS in deployment; an httpOnly, SameSite session
  cookie with an Origin check; rate limiting on ingestion; production refuses default
  secrets (`backend/app/settings.py`).
- **Third-party processing (AI tutor arm only).** When a participant asks the AI tutor,
  their current code, error output and question go to Anthropic's API under the
  deployment's API agreement; [data retention terms of that agreement]. Replies are checked
  before display and every turn is kept for audit (`GET /tutor/log`, researchers only).
- **Code execution.** Submitted code runs in an isolated container with no network,
  a read-only file system and resource limits (`runner/`), never in the API server.
- **De-identified analysis data.** The outcome file used for analysis
  (`GET /experiments/{id}/participants.csv`) contains a per-study pseudonym (a hash of the
  study id and user id), no email, name or code. Error reports (optional Sentry) drop user
  identity, cookies, request bodies and code.
- **Storage.** Pilot, and any in-person sessions: on the researcher's laptop with full-disk
  encryption, the database reachable only from that laptop, backups in a private folder on
  the same disk (`docs/study/PILOT_ON_A_LAPTOP.md`). Hosted sessions: [hosting provider,
  region, encryption at rest, backups: to be filled in for the deployment].

## 5. Participants' rights

From the "Privacy & data" page, at any time, participants can change their choices,
download everything held about them (`GET /me/data`, JSON), delete their study data, or
delete their account and all data (`DELETE /me/data`). Deletion covers every table above.
Withdrawal has no penalty.

## 6. Retention

Study data is deleted 12 months after the study ends, as the consent form says. This is
enforced with `python -m app.cli purge --inactive-days 365 --yes` (dry run without `--yes`),
which deletes every learner account with no activity for that long, with all its data,
exactly as a participant's own deletion does. [Who runs it, and when.] De-identified
outcome files kept for publication contain no identifiers (see section 4) and are retained
under [policy].

## 7. Risks and benefits

**Risks: minimal.** The activity is ordinary coursework-like practice. The main risk is a
breach of confidentiality, mitigated as above; webcam images never leave the participant's
device. Some participants may find being timed or tested mildly stressful; they may skip
effort prompts and stop at any time.

**Benefits.** Practice with feedback on introductory programming; no other direct benefit.
[Compensation / extra credit, with a non-research alternative of equal effort if credit is offered.]

## 8. Before approval: checklist

- [ ] Deployment details in section 4 filled in; HTTPS and backups confirmed.
- [ ] Consent text reviewed by the IRB (`backend/app/consent.py`); bump `CONSENT_VERSION`
      for any change.
- [ ] Retention job scheduled.
- [ ] Who has the researcher role, listed in the application (`python -m app.cli staff`).
- [ ] Pilot (`docs/study/pilot_plan.md`) covered by this approval or a separate one.
