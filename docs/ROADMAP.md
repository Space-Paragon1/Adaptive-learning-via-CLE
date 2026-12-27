# Roadmap: From Prototype to World-Class Adaptive Tutor

_Written 2026-12-13 from a full read of the codebase at commit `cedd192`._

## Where the project stands

The architecture is solid for a prototype. It has a FastAPI backend, a Next.js frontend, telemetry ingestion,
an ML pipeline, a research protocol and CI. The pitch is distinctive: most adaptive tutors adapt to
**what you know**, and this one adapts to **how hard your brain is working right now**.

But several core claims are not true in the code yet, and two of the problems are security or
data-integrity failures. Today the system cannot answer any of its own research questions
(RQ1–RQ3 in `docs/RESEARCH_PROTOCOL.md`). Fix those first. Everything after that is about making
the science real and then proving it works.

---

## Part 1: What's broken (verified in code)

### 🔴 Critical

| # | Problem | Where | Why it matters |
|---|---------|-------|----------------|
| 1 | **Remote code execution.** User code runs with `node` on the API host with full filesystem and network access. `require('child_process').execSync('…')` works. | `backend/app/sequencer.py` `_run_js` | Anyone who can reach the API can take over the server. |
| 2 | **22 of the 39 problems can never be graded correct.** `_infer_func_name` maps only the first 16 problem IDs. The rest fall back to the snake_case ID (e.g. calling `celsius_to_fahrenheit(...)` when the function is `celsiusToFahrenheit`), which throws a ReferenceError. | `sequencer.py` `_infer_func_name` | Correct solutions are marked wrong. That logs `wrong_answer` events, which inflate the load score. The training data is corrupted. |
| 3 | **Webcam features are simulated.** Gaze, head motion and blinks come from `Math.random()`. `face_present` only means "the video stream is on". MediaPipe is never loaded. | `frontend/src/lib/faceMeshProcessor.ts` | Every webcam-based result is noise. The README's claims about FaceMesh and EAR blink detection are not accurate yet. |
| 4 | **A/B testing isn't connected.** `ABEngine.assign_variant` is never called, no `ExperimentAssignment` rows are ever written, and adaptation doesn't depend on a variant. | `ab_testing.py`, `experiments_router.py` | Experiment results are always empty, so RQ3 can't be tested. |
| 5 | **No authorization on sensitive endpoints.** `/admin/retrain`, `/analytics/*` (including the CSV export of all events), and `/experiments` are open to anyone. Ingestion accepts any `session_id` with no ownership check. The default `SECRET_KEY` is hard-coded. | routers, `settings.py`, `main.py` | Anyone can leak research data or poison it. That likely violates any IRB approval. |

### 🟠 High

| # | Problem | Where |
|---|---------|-------|
| 6 | **Docker is broken for grading and ML.** The backend image has no Node, so every submission fails. `MODEL_PATH` resolves to `/ml/artifacts` but the volume is mounted at `/code/ml_artifacts`. Retrain imports matplotlib, seaborn and yaml, which aren't in `backend/requirements.txt`. The production CMD uses `--reload`. | `backend/Dockerfile`, `ml_inference.py`, `admin_router.py` |
| 7 | **Frontend CI and tests are effectively dead.** `next lint` was removed in Next 16. The pinned `eslint@^4` and `eslint-config-next@^0.2.4` are ancient. Jest and ts-jest aren't installed and there is no `test` script, so the two frontend test files never run. | `frontend/package.json`, `.github/workflows/ci.yml` |
| 8 | **No migrations exist.** `alembic/versions/` is missing and the schema comes from `create_all()` at startup. | `backend/alembic/`, `main.py` |
| 9 | **The adaptation logic is inconsistent.** `/problems/next` always uses the heuristic, never the ML model. `submit` computes `next_problem_id` with `load=None` (random), and the UI then calls `/next`, which picks something else. On LOW load the system jumps to the **hardest** unsolved problem (difficulty 5 right after "sum two numbers"). | `problems_router.py`, `sequencer.py` |
| 10 | **`recommended_action` is display-only.** `DECOMPOSE_TASK` and `WORKED_EXAMPLE` show up as a label in the gauge, but nothing in the UI changes. The only adaptation is which problem comes next. | `LoadGauge.tsx`, `Tutor.tsx` |

### 🟡 Science and ML validity

- **Circular training data.** The synthetic data is generated from the same hypotheses the heuristic encodes, so the cross-validation metrics on it measure nothing. Never report them as results.
- **Label and window mismatch.** An effort rating describes the last few minutes, but the features come from a 10-second window ending when the user clicks "Rate", which is a moment when they've stopped working.
- **Leaky cross-validation.** `KFold` mixes the same person's windows across folds. Use `GroupKFold` or leave-one-participant-out.
- **No per-person normalization.** Typing pause times vary hugely between people. Without baselines, the model learns "who is this" instead of "how loaded are they".
- **Hand-coded confidence.** The score is mapped to LOW/MED/HIGH with arbitrary thresholds, and the "confidence" values are fixed numbers rather than a calibrated probability.
- **Untrusted timestamps.** Event `ts_ms` values come from the client clock.
- **Confounded experiment metric.** `completion_rate` (correct ÷ submissions) is biased: the adaptive arms serve easier problems under high load, so they look better automatically. The primary outcome has to be **pre-test to post-test learning gain** on fixed items.
- **Session-level assignment.** Assignment hashes `session_id`, which is regenerated on every page load, so the same person can land in different conditions. Assign by **user**.
- **Protocol steps not built.** The consent form, pre-test, post-test, the 3-minute effort prompts and the SUS survey in the protocol aren't implemented. `consent_telemetry` is hard-coded to `true`.

### ⚪ Engineering hygiene

- N+1 queries in `/analytics/ab_results`, `/experiments/{id}/results` and `/timeline` (one `aggregate_window` query pair per 5 seconds of session).
- The editor is a `<textarea>`.
- Problems live as Python dicts with no skill tags, prerequisites or metadata.
- There is no type checking (mypy/pyright), linting (ruff), E2E tests or dependency updates.
- The README test matrix covers the backend only.

---

## Part 2: What "world class" means here

The code alone won't make this world class. It needs **evidence that it works** plus engineering
that others can trust and reuse. Concrete targets:

| Dimension | Target |
|-----------|--------|
| **Learning impact** | A preregistered study showing higher pre-to-post learning gains than a non-adaptive control, analyzed with mixed-effects models and reported with the effect size and CI, whatever the result. |
| **Load measurement** | Leave-one-participant-out evaluation against real labels. Report AUC for HIGH vs LOW, calibration error, and an ablation of telemetry-only vs telemetry plus webcam. |
| **Adaptivity** | Load *and* mastery drive the choice of instructional move (worked example, faded example, subgoals, hint level, difficulty), not just which problem comes next. |
| **Safety and privacy** | Sandboxed execution, role-based auth, data minimization, deletion on request, and an on-device-only webcam mode. FERPA/GDPR-ready. |
| **Engineering** | Deployed public demo, green CI with backend and frontend tests plus E2E, migrations, observability, and p95 grading latency under 1.5 s. |
| **Openness** | A paper (L@S, AIED, EDM or SIGCSE), an anonymized open dataset with a datasheet, a model card, and reproducible training. |

---

## Part 3: The roadmap

Phases are sequential at the gates (⛔) but overlap inside. Time estimates assume one person
working part-time.

### Phase 0: Make it true (1–2 weeks)

Goal: everything the README claims actually works.

- [x] ~~**Grader:** add a `function_name` (or `entry`) field to every problem and delete `_infer_func_name`. Add a parametrized test that runs each problem's reference solution through the grader and asserts it passes. This test would have caught bug #2.~~
- [x] ~~**Docker:** install Node in the backend image (temporary, until Phase 1 sandboxing), fix the model artifact path (make it configurable with an `ML_ARTIFACTS_DIR` setting), split ML dependencies, and remove `--reload`.~~
- [x] ~~**Frontend tooling:** replace `next lint` with ESLint 9 flat config plus `eslint-config-next` matching Next 16, add `jest`, `ts-jest`, `jest-environment-jsdom` and a `test` script, and run the tests in CI.~~
- [x] ~~**Alembic:** generate the baseline migration and stop calling `create_all` outside tests.~~
- [x] ~~**Adaptation:** use one load-estimation path (`predict_load`) everywhere, make `submit` and `/next` agree, and fix the LOW-load jump (go to difficulty +1, not the maximum).~~
- [x] ~~**README:** label the webcam as "simulated, real implementation in progress" until Phase 2 ships.~~

⛔ **Gate:** CI green on all three jobs. `docker compose up` lets you solve all 39 problems.

> **Phase 0 status (2026-12-13):** done, pending a green CI run with Docker.
> - The reference-solution test found a second data bug besides #2: test 1 of `flatten_depth`
>   had an extra level of nesting, so no correct solution could pass. Fixed.
> - The bank holds **38** problems, not 39.
> - The grader now runs all test cases in one Node process (one spawn per submission instead of
>   one per test) and, where Node supports it, under Node's permission model (no file writes,
>   no child processes). That is **not** a sandbox: network access is still open, so bug #1
>   stays open until Phase 1.
> - Docker can't be built in the session that did this work, so the `docker-build` CI job
>   (which also grades every reference solution inside the image) is the first real check.

### Phase 1: Make it safe and deployable (2–3 weeks)

- [x] ~~**Sandboxed execution in two layers.**~~
  - ~~In the browser: run the learner's code against visible tests in a **Web Worker** with a timeout. Feedback is instant and costs the server nothing.~~
  - ~~On the server: re-run against hidden tests in an isolated runner such as Judge0, or a container with gVisor/nsjail, no network, a read-only filesystem, and CPU, memory and PID limits. Never run code in the API process.~~
- [x] ~~**Auth and roles.** Add `student`, `researcher` and `admin` roles. Protect `/admin`, `/analytics` and `/experiments`. Bind sessions to users and reject writes to sessions the caller doesn't own. Fail startup if `SECRET_KEY` is the default outside dev. Move the token from `localStorage` to an httpOnly cookie.~~
- [x] ~~**Server-side timestamps.** Store a `received_at` value and correct for client clock skew per batch.~~
- [x] ~~**Observability.** Add structured JSON logs, request IDs, Sentry on frontend and backend, and a `/metrics` endpoint.~~
- [ ] **Deployment.** Host the frontend on Vercel and the backend plus Postgres on Fly.io, Render or Railway. Add preview deploys per PR and manage secrets on the platform.
  > **Status (2026-12-15):** everything is built; it is not ticked until a real deploy exists
  > (it needs Fly.io and Vercel accounts and their tokens).
  > - Fly configs for the API (release-time migrations, health check, model volume) and the
  >   runner (`deploy/fly/`). Vercel builds the frontend from `frontend/`, with production
  >   from master and a preview per pull request.
  > - The frontend proxies the API at `/api` (`API_PROXY_TARGET`), so the login cookie is
  >   first-party where third-party cookies are blocked.
  > - Fly VMs always have internet access, so the runner's `hosted` image firewalls all
  >   outgoing traffic, checks that it's blocked (otherwise it won't start), then runs as an
  >   unprivileged user with no capabilities. It has no public IP. CI checks all of this,
  >   and grades every reference solution through it.
  > - Hosting fixes: rate limits keyed on the real client behind proxies
  >   (`TRUSTED_PROXY_HOPS`, forged entries ignored); preview origins via an anchored
  >   `ALLOWED_ORIGIN_REGEX`; `postgres://` URLs switched to the psycopg 3 driver;
  >   production refuses http origins; `RUN_MIGRATIONS=false` so several machines don't
  >   migrate at once.
  > - `.github/workflows/deploy.yml` deploys the runner, then the API, after CI passes on
  >   master. It then runs `deploy/smoke.mjs` against the live site, which checks the page,
  >   the API, a host-only Secure cookie, the CSRF check and account deletion. CI runs the
  >   same smoke test against a local build in proxy mode. The workflow skips until
  >   `FLY_API_TOKEN` is set.
  > - **To do (people):** create the accounts and apps, then follow `docs/DEPLOYMENT.md`.
  > - **Paused (2026-12-15) for budget, resume January 2027:** the Fly apps exist and the
  >   runner was deployed once, then scaled to zero. Database, API and Vercel are not set
  >   up yet. "Progress so far" in `docs/DEPLOYMENT.md` lists where to pick up.
- [x] ~~**Quality gates.** Add ruff, mypy, pre-commit, Playwright E2E for register → solve → rate, and fix the N+1 queries.~~

⛔ **Gate:** a public demo URL. A security review of the sandbox (try escaping it yourself). No unauthenticated data access.

> **Phase 1 status (2026-12-13):** everything except deployment is built; the gate is not passed yet.
> - **Sandbox:** `runner/` service (Node child process per job under Node's permission model,
>   in a container with no network egress, read-only fs, no capabilities, mem/CPU/PID limits)
>   plus an in-browser Web Worker runner. The API never runs learner code when
>   `GRADER_BACKEND=runner`, and production refuses to start otherwise. Escape attempts covered
>   by tests: child processes, file writes, reading other files, worker threads, env leakage,
>   infinite loops, output floods. CI asserts the runner container can't reach the internet.
>   **Not done:** the server still grades the same tests the learner sees. Hidden test sets
>   arrive with content-as-data in Phase 4. gVisor/nsjail would add a kernel boundary on top of
>   the container and is worth adding at deployment time.
> - **Auth:** roles, protected research/admin endpoints, session ownership (404 for foreign
>   sessions), consent enforced at ingestion, httpOnly cookie with an Origin check against CSRF,
>   production secret checks. Also replaced the unmaintained `python-jose` with PyJWT.
> - **Found along the way:** `ts_ms` was a 32-bit column, so ingestion of real millisecond
>   timestamps would fail on Postgres (fixed in migration 0002); the `compile_error` and
>   `runtime_error` features were never emitted by the frontend (now they are); the tutor
>   fetched its first problem before its session existed.
> - **Timestamps:** per-batch clock-offset correction; `ts_ms` is server time, raw client time
>   and receive time are kept.
> - **Quality:** ruff + mypy + pre-commit (Dependabot was tried and removed); N+1 queries removed and guarded by
>   query-count tests; Playwright E2E (register → run → submit → rate) in CI.
> - **Still open for the gate:** deployment (Vercel + Fly/Render/Railway needs account access
>   and secrets) and an independent attempt to break the sandbox.
> - **Frontend Sentry (2026-12-14):** loaded only when `NEXT_PUBLIC_SENTRY_DSN` is set; reports
>   error-boundary crashes and 5xx API errors tagged with the backend's `X-Request-ID`; drops
>   user identity, cookies, request bodies, query strings and typing/console breadcrumbs.

### Phase 2: Real sensing (3–4 weeks)

- [x] ~~**Webcam.** Use MediaPipe **Face Landmarker** (`@mediapipe/tasks-vision`) in a worker at about 10–15 fps. Compute real EAR-based blinks with a per-user calibrated threshold, iris-based gaze, head pose from the facial transformation matrix, face presence, and a frame-quality flag. Still send only numbers.~~
- [x] ~~**Richer telemetry.** Capture inter-key interval distributions (bursts vs pauses), edit-distance trajectory, compile and runtime error *types* parsed from messages, run-without-change loops, idle time, tab and visibility switches, scroll-back to the problem text, and time to first keystroke.~~
- [x] ~~**Event schema.** Version the event schema in shared TypeScript and Python types (generate one from the other with OpenAPI), and validate `payload` shapes on the server.~~
- [x] ~~**Consent flow.** Add a real consent screen with separate toggles, a "what we collect" page, and data export and deletion endpoints.~~

> **Phase 2 status (2026-12-14):** every line built and tested; the gate is the first real-face check below.
> - **Consent:** versioned consent document, append-only consent records, separate choices
>   (18+, take part, telemetry, webcam). Sessions can't start without consent, and ingestion
>   checks it. A Privacy & data page lets participants change choices, download everything
>   (`GET /me/data`) and delete their data or account. Admins can delete a user's data.
> - **Event schema:** `backend/app/event_schema.py` validates every event's payload strictly
>   (unknown fields, free text and out-of-range values are rejected one by one, with reasons).
>   Schema v2; v1 batches are still accepted. `GET /events/schema` publishes it. The TypeScript
>   side (`frontend/src/lib/eventSchema.ts`) is kept in step by hand, not generated; the e2e
>   test asserts the real client sends nothing the server rejects.
> - **Telemetry:** inter-key interval stats, time to first keystroke, idle time, tab switches
>   with hidden time, runs without changes, JS error class (never the message).
>   Schema v3 (2026-12-14) adds the edit-distance trajectory (`edit_progress`: distance from
>   the last snapshot and from the starter code every 10 s, never the code) and re-reading the
>   problem text (`problem_reread`: pointer dwell ≥ 1 s or scrolling it back into view, after
>   the first keystroke). The new features (`edit_churn`, `edit_reverts`, `rereads`,
>   `reread_ms`, plus the v2 ones) are in the training export but not in the current model,
>   which still uses the original 14.
> - **Webcam:** Face Landmarker in the browser at up to 15 fps, wasm and model self-hosted
>   (model pinned by SHA-256). Per-person EAR blink baseline, iris + head-pose gaze, head
>   motion as angular speed, face presence, away events (≥1 s), and quality fields (frames,
>   fps, calibrated). The geometry is unit-tested on synthetic faces; e2e runs the real model
>   on Chromium's fake camera. It runs on the main thread with a capped frame rate, not in a
>   worker. **Not verified on a real face yet:** before a pilot, check blink counts and gaze
>   against a few recorded sessions and tune `ON_SCREEN` and the blink ratios in
>   `frontend/src/lib/faceGeometry.ts`. Earlier webcam rows were simulated: discard them.

### Phase 3: Real labels and a real model (4–6 weeks, overlaps with the Phase 5 pilot)

- [x] ~~**Experience sampling.** Prompt a Paas 1–9 mental-effort rating every ~3 minutes and after each problem, and give NASA-TLX at the end. Set the feature window to match what the label covers (for example, the last 60–180 s).~~
- [x] ~~**Objective anchor.** Include a within-session difficulty manipulation (known easy vs hard items) so the model is validated on something other than self-report.~~
- [x] ~~**Features.** Use multi-scale windows (10 s, 60 s, 3 min) with per-user z-scoring against the first few minutes as a baseline.~~
- [x] ~~**Models.** Start with gradient boosting on the window features, then try a small temporal model (GRU or temporal CNN) on event sequences.~~
- [x] ~~**Evaluation.** Use leave-one-participant-out CV, report AUC, MAE and expected calibration error, run a **telemetry-only vs plus-webcam ablation** (a key result for the paper), and add SHAP for interpretability.~~
- [x] ~~**MLOps.** Register model versions (MLflow, or a versioned `artifacts/` with a manifest), turn retraining into a background job instead of a blocking subprocess inside the request, run new models in **shadow mode** before promotion, and log `model_version` on every prediction.~~
- [x] ~~**Synthetic data:** keep it only for smoke tests and never report metrics from it.~~

> **Phase 3 status (2026-12-14):** every line built and tested; what's missing is real data (the pilot).
> - **Experience sampling:** a non-blocking Paas 1–9 prompt every ~3 min while the learner is
>   active, after each solved problem (at least 1 min after the last prompt), and on demand
>   ("Rate my effort" replaces the 1–7 slider). Unanswered prompts close after 1 min and are
>   stored as skips, with the response time of answered ones. Each rating covers the time since
>   the previous prompt, clamped to 60–180 s, ending when the prompt appeared; correlations and
>   both training exports use exactly that window. Old slider labels are pooled on 0–1.
>   Raw NASA-TLX is a study step right after the learning phase (before the post-test, so it
>   describes the learning, not the test); results report it per arm.
> - **Objective anchor:** `anchor_pairs` (0–3) in a study config starts the learning phase with
>   known-easy (difficulty 1) and known-hard (difficulty 4) problems, counterbalanced ABBA/BAAB per
>   person, identical across arms, items rotated per person. A trial ends when solved or after 4
>   minutes ("Move on"); the problem list is locked during a trial. `/analytics/anchor` compares,
>   within each person, mean estimated load (sampled every 10 s while active) and Paas ratings on
>   hard vs easy trials: mean difference, paired dz, t-test p, share of people higher on hard, and
>   a pooled AUC. Shown on the dashboard. **Caveat:** difficulty-1 vs difficulty-4 is the bank's
>   own rating; the pilot should confirm the items really differ in demand (solve rates, time).
> - **Features:** `backend/app/load_features.py` builds 145 features, the same for every live
>   estimate (`/load`, sequencing, timelines, heatmap, anchor) and every training row: the 24 window
>   features over 10 s, 60 s and 3 min, each also z-scored against the learner's first 3 active
>   minutes (earliest session first; only data up to the estimated moment, so nothing looks ahead).
>   Counts are compared as rates per 10 s; a 0 in a mean (no typing, no face) is "not measured";
>   per-feature minimum spreads and a ±5 clip keep a quiet baseline from exploding; z-scores are 0
>   until 1 active minute exists (`baseline_ready`). The 10 s features keep their names, so the
>   heuristic and old models are unchanged. Both training exports (`ml/export_training_data.py`
>   and `/admin/retrain`) now go through `backend/app/training_data.py`; the hand-copied feature
>   code in the ml script is gone. Rows carry a `participant` column for LOPO evaluation.
>   **Caveats:** the export no longer uses each label's own window as the feature window; the 60 s
>   and 3 min scales bracket it instead, which is what a live estimate can see. The longer scales
>   are compared with a 10 s baseline, so their z-scores are conservative. The baseline also covers
>   the learner's first minutes on the tutor, which include getting used to it.
> - **Models and evaluation:** `ml/train.py` compares gradient boosting, random forest and ridge on
>   the 145 features, plus a small causal temporal CNN (1-D convolution, ReLU, mean and last-step
>   pooling) on the 18-step sequence of 10 s features before each label, exported alongside the
>   CSV (`training_sequences.npz`). All are scored leave-one-participant-out (grouped 10-fold above
>   40 people) with MAE, Pearson r, AUC (labels above vs below the scale midpoint) and ECE of the
>   0-1 load score, each with a 95% cluster bootstrap over participants. The best tabular model
>   runs the ablation (all / telemetry only / old 10 s raw features), is refit on all rows and
>   saved with SHAP values and a calibration plot. New `ml` CI job: lint, a numerical gradient check
>   of the CNN, metric tests and an end-to-end `train.py` run.
>   **Caveats:** the temporal model is written in numpy (PyTorch's wheels are too heavy for this
>   setup) and isn't deployed, because live estimates use the tabular model; a GRU would need
>   PyTorch. The model is still chosen on the same LOPO folds that report its score, which
>   flatters the winner slightly; with real data, add a held-out set of participants or nested CV.
>   No real-data results yet: the pipeline has only seen synthetic data.
> - **MLOps:** a versioned `ml/artifacts/` (`models/<version>/` with model, feature names,
>   evaluation report and plots; `manifest.json` names production and shadow). `POST /admin/retrain`
>   starts a background job (thread, own DB session, one at a time, stale jobs failed) and returns
>   202; the new model is registered as the **shadow**: it predicts on every live estimate, logged
>   but never shown, and `GET /admin/models` compares it with production (label agreement, score
>   difference, and each one's error against Paas ratings in the same windows) before an admin
>   promotes it. Every served estimate (`/load` and sequencing) is stored in `load_predictions`
>   with `model_version` (and the shadow's), returned by `/load`, and included in participant
>   export and deletion. Workers re-read the manifest when it changes, so a promotion reaches all of
>   them. **Caveat:** the job runs in a thread of the API process, not a separate worker queue;
>   fine for one server, and a restart marks a running job failed. Logging every 3 s poll adds a
>   row per learner per 3 s.
> - **Synthetic data:** the generator marks its rows `source=synthetic`; `train.py` warns, marks the
>   report and the version `reportable: false`, refuses data mixing synthetic and real rows, and
>   the API refuses to promote a synthetic model (`train.py --promote` still can, for local
>   development).

### Phase 4: Real adaptivity (4–6 weeks)

- [x] ~~**Content as data.** Move problems to versioned YAML or JSON with `skills[]`, `prerequisites[]`, `difficulty`, a hidden test set and a reference solution. Grow the bank to 100+ items.~~
- [x] ~~**Item types from cognitive load theory.** Add worked examples, faded examples, completion problems, **Parsons problems**, subgoal-labelled walkthroughs and full problems.~~
- [x] ~~**Learner model.** Track per-skill mastery with Bayesian Knowledge Tracing, or Elo/IRT, which is simpler and works well with little data.~~
- [x] ~~**Policy.** Pick the next instructional move from mastery and load together:~~
  - High load + low mastery → worked example or Parsons problem
  - High load + mid mastery → subgoal decomposition or a level-1 hint
  - Low load + high mastery → harder item or a new skill
  - Medium load → stay in the zone and keep going

  Start with explicit rules. Then move to a **contextual bandit** (Thompson sampling) that logs action propensities so you can evaluate policies offline.
- [x] ~~**Act on `recommended_action`.** Make the UI actually show the decomposition, worked example or faded version.~~
- [x] ~~**LLM tutor (optional, high impact).** Add a Claude-powered hint and explanation assistant whose scaffolding level depends on load and mastery. Add guardrails so it never outputs a full solution, log every response, and include it as its own experiment arm.~~
  > **Status:** done. An "AI tutor" panel answers "Ask for a hint", "Explain my error" and "More help",
  > with an optional question. The scaffolding level (1 nudge, no code; 2 hint, one line; 3 next step,
  > three lines) comes from load × mastery of the item's main skill; "More help" goes one level up.
  > The model (Claude, via the Anthropic SDK, structured JSON output, server-side refusal fallbacks)
  > never sees the reference solution. Every reply is checked before it is shown: it must not define
  > the entry function, carry more code than its level allows, or repeat more than 40% of the
  > reference solution's 4-token sequences. Blocked replies, refusals, API errors and a server without
  > credentials all fall back to the item's authored level-1 hint. Every turn (request, raw reply,
  > what was shown, guardrail outcome, model, tokens, latency, the learner's helpful rating) is stored
  > in `tutor_responses`, exported and deleted with the learner's data, and auditable at `/tutor/log`.
  > It is an arm: a variant sets `"tutor": "llm"` (default `"off"`), each reply logs a `tutor`
  > exposure, and `LLM_TUTOR_ENABLED` is the server switch. Tests and e2e use an offline fake model.
  > See [LLM_TUTOR.md](LLM_TUTOR.md).
- [x] ~~**Editor.** Switch to Monaco or CodeMirror 6 with inline error markers.~~

> **Phase 4 status (2026-12-15):** done, including the optional LLM tutor.
> - **Content as data:** the bank lives in `backend/content/`: `skills.yaml` (12 skills with a
>   prerequisite graph) and `problems/<unit>.yaml` (105 items, difficulty 1–5, every skill
>   covered). Each item has an integer `version`, `skills[]`, optional `prerequisites[]`
>   (default: the main skill's), visible `test_cases`, at least two `hidden_tests` and a
>   `reference_solution` with `// SUBGOAL:` comments (Phase 4b derives item types from them).
>   `app/content.py` validates everything at start-up with pydantic (unknown skills,
>   prerequisite cycles, duplicate ids, tests without `expected` all fail loudly) and hashes the
>   files into a bank version. `scripts/fill_expected.py` fills hidden `expected` values from the
>   reference solution, and `--check` keeps them in sync in CI.
> - **Hidden tests:** graded in the same sandboxed run as the visible ones; the student sees only
>   "Hidden test N: gave a wrong answer / threw TypeError", never the input or expected value.
>   Submissions store hidden counts and the item `version` they were graded against
>   (migration 0012).
> - **Grader:** class problems now use one generic harness (`"method"` or `"method:<json arg>"`
>   commands) in the runner, the in-process grader and the browser worker, so new
>   data-structure items need no grader code.
> - **Item types:** `app/item_types.py` derives every type from an item's SUBGOAL-annotated
>   reference solution, so no extra content is written: worked example, step-by-step subgoal
>   walkthrough, Parsons (seeded shuffle, line ids that don't leak the order), completion (the
>   largest step blanked) and faded (the last *k* steps blanked, *k* adjustable). Blanks stop
>   at a scope's closing line and keep brackets balanced; a test parses every faded and
>   completion variant of all 105 items with Node. `GET /problems/{id}/as/{type}` serves a
>   view and logs it in `item_presentations` (migration 0013), and each submission records
>   its item type, so the learner model can discount answers given with support in view.
>   The tutor has a "Practice as" switch; 4d lets the policy choose instead.
> - **Learner model:** Elo / one-parameter IRT per (learner, skill) in `app/learner_model.py`:
>   P(correct) = σ(θ − b), b from the item's difficulty, θ moved by K·w·(y − p) after every
>   graded submission (K shrinks with attempts; secondary skills get half weight; w is
>   discounted by the most support the learner had in view for that item, from the
>   presentation log). Mastery = P(solving a difficulty-3 item unaided), banded low/mid/high.
>   `GET /me/mastery`; included in data export and deletion.
> - **Policy:** `app/policy.py` turns (load, mastery band) into the roadmap's moves.
>   `POST /policy/decide` logs every decision with its context, candidate moves, move and
>   propensity; the next graded submission in the session sets its reward. A variant's
>   `policy` is `rules` (first move), `bandit` (Thompson sampling over Beta posteriors per
>   context and move, bounded by the rules' moves, propensity from 2 000 extra draws) or `off`
>   (control). `GET /analytics/policy` gives per-cell rewards and IPS / SNIPS estimates of the
>   rules and of each "always this move" policy; a test checks IPS recovers a known value
>   from simulated bandit logs. `GET /problems/next/{sid}?harder=true` serves the "harder" move.
> - **The UI acts on it:** after a wrong answer, after a correct one, and when load first reads
>   HIGH (at most once per 90 s per problem) the tutor asks `POST /policy/decide` and offers the
>   move in a card: worked example, Parsons, subgoal walkthrough, first hint or a harder next
>   problem. Accepting carries it out (views are logged with `source=policy`); the learner's
>   answer is stored on the decision (`accepted`, migration 0015). No moves are offered during
>   objective-anchor trials. The gauge no longer shows the old heuristic action, which nothing
>   acted on. Found along the way: the hint panel kept its revealed level across problems.
> - **Editor:** CodeMirror 6 with JavaScript highlighting and inline syntax-error markers from
>   the editor's own parse tree (gutter dot, underline, message). Auto-closing brackets and
>   autocompletion are left out on purpose: they change the keystroke signal and are help the
>   study doesn't control. Keystroke telemetry now counts the characters each user transaction
>   inserts and deletes; text the app sets is not counted as typing.
> - **LLM tutor:** done (2026-12-15); see its status note above.

### Phase 5: Prove it (8–12 weeks, in parallel with Phase 4 polish)

- [x] ~~**A/B wiring.** Assign variants at the **user** level, stratified by pre-test score, persisted in `ExperimentAssignment`, and actually used to switch behavior. Add an exposure log.~~
- [x] ~~**Study flow.** Build consent → pre-test (fixed, isomorphic items) → learning phase → post-test → SUS survey, with a delayed retention test if possible.~~
- [x] ~~**Power analysis.** Three arms with 30 people each only reliably detect large effects (around d ≈ 0.6). Either cut to two arms (adaptive vs control) or recruit more people.~~
- [ ] **Preregistration.** Preregister on OSF: hypotheses, primary outcome (normalized learning gain), and the analysis plan (mixed-effects with random intercepts per participant).
- [ ] **IRB.** Get IRB approval before collecting real data. Phase 1's auth and data-protection work is required for that.
- [ ] **Pilot.** Run a pilot with 8–12 people first to fix UX issues and check the instruments. Then run the main study.
- [x] ~~**Researcher dashboard.** Replace `completion_rate` with learning gain, show assignment balance checks, and show per-problem load heatmaps.~~

> **Phase 5 status (2026-12-15):** A/B wiring, the study flow, the researcher dashboard and the
> power analysis done. Preregistration, IRB and pilot need people to act; everything they
> need from the software side is ready (below).
> - **Power analysis:** `analysis/power.py` (checked against Cohen's tables and a Monte Carlo
>   ANCOVA), written up in `docs/study/power_analysis.md`. Three arms of 30 detect only
>   d ≈ .71–.74; recommended: two arms (control vs adaptive), about 58 randomized per arm
>   for d = .5 with ANCOVA (pre/post r = .5, 15% attrition), and longer tests: six items
>   give a simulated KR-20 of about .55.
> - **Preregistration (draft):** `docs/study/preregistration.md` follows the OSF template;
>   `analysis/primary.py` runs exactly that plan (ANCOVA for H1, normalized gain, TLX,
>   mixed model with random intercepts, multiple-imputation sensitivity analysis,
>   attrition by arm) on `GET /experiments/{id}/participants.csv`, a de-identified
>   per-participant export with item-level scores. Tests check it recovers simulated
>   effects, keeps about 5% false positives under the null, and Bonferroni-corrects three arms.
>   **To do (people):** settle the open decisions, then submit on OSF before data collection.
> - **IRB (draft sections):** `docs/study/irb_protocol.md`: data inventory table by table,
>   protection, participants' rights and risks, each tied to the code. Retention is now
>   enforceable: `python -m app.cli purge --inactive-days 365 [--yes]`.
>   **To do (people):** the IRB application itself.
> - **Pilot:** `docs/study/pilot_plan.md` and `analysis/pilot.py` (funnel, floor/ceiling,
>   KR-20, item difficulty and discrimination with flags, form equivalence, SUS, time).
>   **To do (people):** run it with 8–12 people after IRB approval.
> - `docs/RESEARCH_PROTOCOL.md` rewritten: it still described three arms, hash-based
>   assignment and a 1–7 effort scale.
> - **Ready to hand in (2026-12-15):** everything the people-steps need from the software
>   side is now written.
>   - *Preregistration:* `docs/study/OSF_SUBMISSION.md`: settling the open decisions,
>     tagging the analysis code, and a field-by-field map from the draft to OSF's form.
>   - *IRB:* `docs/study/irb/`: a guide to the form (which document answers which
>     section), recruitment texts, a debriefing sheet and `instruments.md`, a printable
>     copy of every test and questionnaire generated from the code (a test keeps it current).
>   - *Pilot:* runs free on one laptop (`docs/study/PILOT_ON_A_LAPTOP.md`):
>     `deploy/pilot/pilot.sh` starts a locked-down setup (`docker-compose.pilot.yml`:
>     generated passwords, nothing reachable from the network), creates the study, exports
>     the de-identified file and backs up the database. CI runs it end to end. Session
>     checklist and observation sheet included.
>   - *Instruments:* the knowledge tests now have 12 isomorphic items per form, as the
>     power analysis recommended (simulated KR-20 about .70 instead of .55); new
>     `app.cli` commands manage experiments and list staff without the raw API.
>   **Still to do (people):** IRB submission, pilot sessions, OSF registration.

> **Earlier Phase 5 status (2026-12-14):** A/B wiring, the study flow and the researcher dashboard done.
> - **A/B wiring:** each user gets one arm per experiment (`ExperimentAssignment.user_id`,
>   unique per experiment), made on their first session while the experiment runs. Arms are
>   balanced within strata by weighted minimisation with random tie-breaks. The arm decides
>   sequencing (`fixed` curriculum, `heuristic` load or the `ml` model) and whether the load
>   gauge is shown; the learner never sees the arm name. Exposures are logged when a session
>   starts and on every next-problem decision. Results report participants, sessions,
>   exposures and submissions per arm. Researchers start and stop experiments with
>   `PATCH /experiments/{id}`. In a study, the stratum is the pre-test band (`pretest_low` /
>   `pretest_high`); otherwise everyone is in `no_pretest`.
> - **Study flow:** a `study` block in the experiment config (`learning_minutes`, optional
>   `retention_days`) turns it on. After consent: pre-test → learning phase (the tutor, with a
>   countdown banner; the learner ends it after the minimum time) → post-test → SUS → optional
>   retention test, each done once and enforced in order by the server (no tutoring outside
>   the learning phase). Tests are six code-tracing items in three isomorphic forms, pre/post
>   counterbalanced, form C for retention; every answer key is checked by running the code
>   with Node. Results add mean pre/post/retention scores, normalized change (Marx &
>   Cummings, 2007) and SUS per arm. Study steps are included in data export and deletion.
>   **Still to do:** the items are a first draft; the pilot should check their difficulty
>   and reliability before the main study.
> - **Researcher dashboard:** pick an experiment to see each arm's pre/post/retention scores,
>   SUS, and normalized learning gain with a 95% CI (table plus a forest plot); completion rate
>   is gone. Balance checks: sample-ratio mismatch (chi-squared vs the configured weights,
>   flagged at p < 0.01), participants per arm within each pre-test stratum, and the largest
>   pre-test Hedges' g between arms against What Works Clearinghouse thresholds (0.05 / 0.25).
>   The load heatmap estimates load every 10 s while a learner is active, attributes it to the
>   problem they were on, and shows mean load or time at high load per problem and arm. Also
>   fixed: the summary cards crashed when no effort ratings existed yet.

### Phase 6: World-class differentiation (ongoing)

- [ ] **Paper.** Write up the load-model validity, the webcam ablation and the RCT outcome. Submit to L@S, AIED, EDM or SIGCSE.

  > **Status (2026-12-15):** a draft and its number pipeline are ready; the paper waits for data.
  > - `docs/paper/manuscript.md` covers both studies: the estimator's validity (prediction of
  >   effort, the objective anchor, the webcam and multi-scale ablations) and the RCT (H1–H4,
  >   attrition, sensitivity). The system and method sections come from the code and the
  >   preregistration; references are real works but must be checked. Introduction, related
  >   work and discussion are outlined for the authors.
  > - Every result is a slot filled by `analysis/paper.py` from what `analysis/primary.py`,
  >   `ml/reproduce.py` and `/analytics/anchor` wrote, in APA format. Synthetic inputs are
  >   refused, missing numbers are marked rather than guessed, and a test keeps the
  >   manuscript's slots and the script in step.
  > - The instruments appendix (`docs/study/irb/instruments.md`) and the code tag to cite
  >   (`prereg-v1`, `docs/study/OSF_SUBMISSION.md`) are linked from the Open science section.
  > - **To do (people):** collect the data, write the bracketed sections, choose the venue.
- [x] ~~**Open science.** Release an anonymized dataset with a datasheet, a model card, and a reproducible training notebook.~~

  > **Status:** the tooling is done; the first release waits for real participants.
  > - A new optional consent item lets each learner opt in to open data (consent `2026-12-v2`).
  > - `python -m app.cli release --out DIR` writes sessions, events, webcam, submissions, windows and
  >   participants CSVs for opted-in learners only. Codes come from a per-release salt that is then
  >   thrown away. There are no ids, emails, code or dates, event payloads are allow-listed, releases
  >   under 5 people are refused, and `MANIFEST.json` carries checksums.
  > - The datasheet and model card are in `docs/open_science/`.
  > - `ml/reproduce.ipynb` (generated from `ml/reproduce.py`) verifies the checksums and re-runs the
  >   leave-one-participant-out evaluation and the webcam ablation, deterministically.
- [x] ~~**Instructor view.** Show class-level load hotspots ("problem 14 overloads 60% of students") so instructors can fix the content itself.~~

  > **Status:** done. A new `instructor` role (between student and researcher) opens `/instructor`.
  > `GET /instructor/hotspots` ranks items by the share of learners overloaded on them (a learner
  > is overloaded on an item when ≥50% of their load samples there read HIGH). It also gives solve
  > rate, median submissions, hint use, median time and the most common error, each with a
  > plain-language reason and a suggested fix. Only class totals are returned, and items with
  > fewer than 5 learners are withheld (k-anonymity). Instructors cannot reach `/analytics/*`.
- [x] ~~**Integration.** Support LTI 1.3 so the tutor can live inside Canvas or Moodle.~~

  > **Status:** done for launches (docs/LTI.md). `/lti/login` starts the OIDC login with a
  > one-time state and nonce (10 minutes, spent on first use, bound to the browser by a cookie).
  > `/lti/launch` verifies the platform's RS256 `id_token` against its JWKS (cached, with
  > rate-limited refetch on key rotation), along with issuer, audience/azp, expiry, nonce and
  > the LTI claims (1.3.0, resource-link launch, registered deployment). Platform users are
  > linked by issuer + `sub` and never by email. LMS instructor roles map to `instructor`,
  > and LTI never grants researcher or admin. Learners still see the consent screen.
  > Platforms are registered with `python -m app.cli lti-add-platform`, and the tool's key is
  > published at `/lti/jwks`. Tested against a fake platform in `tests/test_lti.py` (27 tests)
  > and end to end in a browser (`e2e/tests/lti.spec.ts`). Not yet: Deep Linking and grade
  > passback (AGS).

- [x] ~~**Privacy frontier.** Offer an on-device-only mode (webcam features never leave the browser) and optional federated personalization of the load model.~~

  > **Status:** done (docs/PRIVACY_MODE.md). "Keep on this device" is the default webcam mode,
  > and the only one without webcam consent. The session is flagged `webcam_on_device`, so the
  > server refuses webcam uploads for it. The browser fills in the 36 webcam model columns
  > against a baseline kept on the device, and runs the production model, exported as JSON by
  > `app/portable_model.py` (gradient boosting, random forest, ridge; exact to 1e-9 against
  > scikit-learn), or the heuristic. Policy moves use the server's telemetry-only estimate,
  > so nothing derived from the camera is sent. A shared fixture
  > (`scripts/make_on_device_fixture.py`) keeps the browser exactly equal to the server's code.
  > An e2e test checks that no request carries a webcam measurement. Personalization: a
  > per-learner calibration fitted on the device to the learner's effort ratings. Federated
  > (opt-in): two clipped, noised numbers per learner, averaged by the server and published
  > only from 5 learners up. This is not a formal differential-privacy guarantee, and the
  > docs say so.

- [x] ~~**More languages.** Add Python via Pyodide in the browser sandbox.~~

  > **Status:** done. Learners pick JavaScript or Python above the problem (remembered per browser);
  > 15 Python items (`backend/content/problems/python.yaml`, functions and a class) get their own
  > `?language=` filter on the list and on the next-problem policy. "Run tests" runs the visible tests
  > in the browser with Pyodide in a module Web Worker (killed and re-warmed on a 3 s timeout); the
  > server re-grades every submission, hidden tests included, in the runner with `python3 -I -B`
  > behind a PEP 578 audit-hook sandbox (no file writes, sockets, subprocesses or native-module
  > imports; 512 MB memory cap). Both sides use the same `harness.py`, so they judge answers alike.
  > All five item types work for Python (`# SUBGOAL:` comments; faded blanks never cut a block
  > header from its body). The objective anchor stays JavaScript-only so its two pools stay comparable.

- [x] ~~**Accessibility.** Pass a WCAG 2.1 AA audit, support the editor fully from the keyboard, and respect reduced motion.~~

  > **Status:** the automated parts are done; a manual audit remains. Every page passes an axe-core
  > WCAG 2.1 AA audit in CI (`e2e/tests/a11y.spec.ts`), after fixing low-contrast text, editor syntax
  > colours and heatmap cells. The editor is usable from the keyboard: there is a skip link,
  > Esc then Tab leaves the editor, and Ctrl+M toggles Tab focus, with an announced hint. Reduced
  > motion turns off transitions. Automated rules can't prove AA. Of the manual checks in
  > `docs/ACCESSIBILITY.md`, everything but the screen-reader pass is now covered by tests (2026-12-15):
  > - reflow at 320 px;
  > - Parsons by keyboard, with announced moves;
  > - the gauge's meaning without colour (a text label, and an image name);
  > - no disappearing content: the effort prompt's timeout stops once it is used (WCAG 2.2.1);
  > - the AI tutor panel, audited with axe.
  >
  > Before the screen-reader pass (2026-12-15), fixes for what a screen reader would trip on:
  > the sign-in dialog has real labels, autofill purposes (WCAG 1.3.5), a selected state on
  > Login/Register and an announced error; revealed hints and the Submit result are read out.
  > e2e tests cover each. `docs/SCREEN_READER_TEST.md` is a step-by-step VoiceOver script
  > (NVDA notes included) saying what each step should announce, run locally with the
  > offline AI tutor.
  >
  > **Automated screen-reader walk-through (2026-12-26):** a script went through every step of that
  > guide (A to I) in a browser and recorded what a screen reader gets: each control's role, name
  > and state, the Tab order, the headings, every live announcement and where focus is after
  > each action. It found and fixed:
  > - focus dropped to the page body after Sign In, Run tests, Submit and Ask for a hint (busy
  >   buttons were disabled; they now stay focusable with `aria-disabled`), after picking an
  >   effort rating (focus now returns to "Rate my effort") and after rating an AI reply (focus
  >   now moves to "Thanks for the feedback");
  > - new screens (consent, each quiz and questionnaire, the end page, Privacy & data, the tutor)
  >   left focus on the page body; focus now moves to the screen's heading or work area, but only
  >   after the learner did something, so a page load still starts at the skip link;
  > - the sign-in screen: focus starts in the Email field, and "Skip to main content" now has a
  >   target there;
  > - the local test run and the effort check were added to the page with their text already
  >   in them, which screen readers often don't read; both now go through regions that are
  >   always on the page;
  > - names that ran words together ("older.(required)", "Keep on this deviceYour load…").
  > A new e2e test keeps these in place. A script can't hear VoiceOver, so a short listen by a
  > person is still needed.
  >
  > **Done (2026-12-27):** a person ran the short check in `docs/SCREEN_READER_TEST.md` with
  > VoiceOver and Safari on a Mac, and all 8 steps sounded as described. NVDA on Windows has not
  > been tried; it's optional, and worth doing if a pilot participant uses Windows.
- [x] ~~**Visual redesign.** Give the tutor, study pages and dashboards one calm, readable look that keeps every accessibility guarantee.~~

  > **Status (2026-12-17):** the "Chalkboard" design from `docs/design/chalkboard/` (handoff in
  > `HANDOFF.md`) is built into every screen.
  > - Dark green board, chalk text and one butter accent, with Zilla Slab, IBM Plex Sans and IBM Plex
  >   Mono self-hosted through `@fontsource` (no requests to Google Fonts). New editor colours.
  > - Tutor: three columns from 1280 px (gauge and problems, work, help), a gauge strip and a folding
  >   problem list below that. The gauge is a 31-tick arc with a 10-minute trend line. Problems are
  >   grouped by level with solved counts. Hints, AI tutor and webcam are stacked, not tabbed.
  >   Parsons lines can now be dragged as well as moved by keys. A failed submit says so instead
  >   of showing "Wrong (0/0)".
  > - Consent and privacy pages: the webcam choice is two equal options ("Keep on this device" is
  >   the default). Study pages show progress steps, and the quiz intros now say "Twelve questions".
  > - Dashboard: experiment first, sessions last, a "What this shows" line on each panel, plain
  >   names for features, and new "Export outcomes", "Export load table" and "Export all events"
  >   buttons. Class hotspots and the error page follow the same style.
  > - Tests: unit tests for the new heatmap and correlation colours (contrast still checked),
  >   CSV export and the gauge; an e2e test for dragging a Parsons line. The axe audits and the
  >   320 px reflow test still run on every page.
  > - Consent `2026-12-v4` (2026-12-17): the webcam section now describes both choices, "Keep on
  >   this device" (the default; only the fact that the mode was used is recorded) and "Share with
  >   the study", plus the opt-in blurred calibration numbers. Everyone is asked to consent again.
  >   A test keeps the consent text and the two on-screen options in step.
  > - **To do (people):** show the new consent page layout and the `2026-12-v4` text to the ethics
  >   board before using them.

---

## Suggested order for the next 4 weeks

1. **Week 1:** Fix the grader (#2) with the reference-solution test, Docker (#6) and frontend CI (#7).
2. **Week 2:** Lock down the endpoints (#5), add the browser Web Worker runner and a server sandbox (#1), and add migrations (#8).
3. **Week 3:** Implement real MediaPipe webcam features (#3) and the consent flow.
4. **Week 4:** Wire the A/B assignment by user (#4), build pre/post tests, and start drafting the IRB application and preregistration.

After that, the project is honest, safe and ready to collect real data. Everything in Phases 3–6
depends on that data.
