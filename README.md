# Adaptive Learning via Cognitive Load Estimation

[![CI](https://github.com/Space-Paragon1/Adaptive-learning-via-CLE/actions/workflows/ci.yml/badge.svg)](https://github.com/Space-Paragon1/Adaptive-learning-via-CLE/actions)

An AI-driven, web-based CS tutoring system that **estimates learners' cognitive load in real time** using interaction telemetry and privacy-preserving webcam features, then **adapts instruction dynamically** to optimize learning outcomes.

## Architecture

```mermaid
graph LR
    A[Browser] -->|Telemetry + Webcam| B[FastAPI]
    B -->|Store| C[(SQLite / PostgreSQL)]
    B -->|Features| D[ML Model]
    D -->|Load Score| B
    B -->|Adaptive Response| A
    E[ML Pipeline] -->|Train / Retrain| D
```

## Features

- **Real-time cognitive load estimation** from 14 behavioral + visual signals
- **Adaptive problem sequencing** — difficulty moves one level from the learner's current level based on estimated load (LOW → +1, HIGH → −1, otherwise stay)
- **Privacy-first webcam pipeline** — MediaPipe Face Landmarker runs in the browser (wasm and model served by the app itself); only numeric features are transmitted, never video or landmarks. Blinks use a per-person calibrated eye-aspect-ratio threshold, gaze combines iris position and head pose, and head motion is angular speed from the facial transformation matrix. Gaze is relative (head facing the camera, irises centred), not calibrated to screen coordinates. Features recorded before this change (roadmap Phase 2) were simulated and should be discarded.
- **105 CS problems as data** over 12 skills with a prerequisite graph, visible and hidden tests, and SUBGOAL-annotated reference solutions that CI grades on every push
- **Item types from cognitive load theory** — any problem as a worked example, subgoal walkthrough, Parsons, completion or faded problem, all derived from its reference solution
- **Learner model and policy** — per-skill Elo mastery; load × mastery rules (or a Thompson-sampling bandit bounded by them) choose the next move, which the tutor offers and carries out; every decision is logged with its propensity for off-policy evaluation
- **CodeMirror 6 editor** with inline syntax-error markers
- **ML training pipeline** — gradient boosting, random forest and ridge plus a small temporal CNN, evaluated leave-one-participant-out (MAE, r, AUC, calibration error, bootstrap CIs), with a telemetry-only vs webcam ablation and SHAP
- **Model versions and shadow mode** — `POST /admin/retrain` trains in the background; each model is a registered version that runs in shadow (logged, not served) until an admin promotes it, and every served estimate is logged with its model version
- **A/B testing framework** — deterministic hash-based variant assignment with chi-squared significance testing
- **Research dashboard** — load timelines, feature correlations, experiment comparisons
- **Role-based auth** (student / instructor / researcher / admin) with an httpOnly-cookie JWT; sessions belong to their user, and research data needs the researcher role
- **Sandboxed grading** — learner code runs in an isolated `runner` container (no network, read-only, resource-limited), never in the API; visible tests also run instantly in a browser Web Worker
- **Server-side timestamps** with per-batch clock-skew correction
- **Observability** — JSON logs with request IDs, Prometheus `/metrics`, optional Sentry on the backend and frontend (errors tagged with the API request ID; no personal data or code)
- **Rate limiting** on all ingestion endpoints (slowapi)
- **Error boundaries** on frontend to prevent full-page crashes
- **Docker deployment** — one-command startup with PostgreSQL

## Quick Start

### Prerequisites

- **Python 3.11+** (tested on 3.13)
- **Node.js 18+** (tested on 24)
- **npm 9+**
- **Git**

### Option 1: Docker (Recommended)
```bash
git clone https://github.com/Space-Paragon1/Adaptive-learning-via-CLE.git
cd Adaptive-learning-via-CLE
docker compose up
# Open http://localhost:3000
```

### Option 2: Local Development

#### Backend
```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Create / upgrade the database schema (Alembic manages the schema)
alembic upgrade head

# (After registering in the UI) make yourself an admin, which includes researcher access:
python -m app.cli set-role you@example.com admin

# Start the API server (use venv Python explicitly on Windows)
.venv\Scripts\uvicorn app.main:app --reload --port 8000
# API docs at http://localhost:8000/docs
```

> **Windows / OneDrive note:** If you see `OSError: [Errno 22] Invalid argument` on startup,
> run `.venv\Scripts\pip install --force-reinstall anyio websockets` to fix broken OneDrive
> placeholder files, then retry. Also right-click the project folder in Explorer →
> "Always keep on this device" to prevent recurrence.

#### Frontend (new terminal)
```bash
cd frontend
npm install
npm run dev
# Open http://localhost:3000
```

#### First Use
1. Open http://localhost:3000
2. Click **Register** and create an account
3. Start solving problems — the system adapts difficulty in real time based on your cognitive load
4. Rate your effort (1–7 slider) to contribute labeled training data
5. Visit http://localhost:3000/dashboard for analytics

### ML Pipeline

#### Option A — Synthetic smoke test (no real data needed)
```bash
cd ml
pip install -r requirements.txt
python generate_synthetic_data.py   # 600 synthetic rows, marked source=synthetic
python train.py --promote            # serve it at once (development only)
# Saved under ml/artifacts/models/<version>/ and registered in ml/artifacts/manifest.json
```
Synthetic data exists to check the pipeline runs. Its models are marked `reportable: false`, the API
refuses to promote them, and **their metrics must never be reported**. Mixing synthetic and real rows
is an error.

#### Option B — Retrain on real collected data (via API, admin)
```bash
curl -X POST http://localhost:8000/admin/retrain             # 202 {"id": ...}: runs in the background
curl http://localhost:8000/admin/retrain/jobs/<id>           # queued / running / succeeded / failed
curl http://localhost:8000/admin/models                      # versions, metrics, shadow vs production
curl -X POST http://localhost:8000/admin/models/<version>/promote
```
A job exports the real labels (at least 10), runs `ml/train.py` and registers the new model as the
**shadow**: on every live estimate it predicts alongside the production model, and its predictions
are logged but never shown. `GET /admin/models` compares the two (label agreement, score difference,
and each one's error against the Paas ratings given meanwhile) so you can promote with evidence.
Every served estimate is stored in `load_predictions` with its `model_version` (`heuristic` when no
model is in use), and `/load` returns it. Workers pick up a promotion by themselves (the manifest is
re-read when it changes). An old single-file `load_model.joblib` is served as version `legacy`.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 16, TypeScript, Tailwind CSS 3, Recharts |
| Backend | FastAPI 0.115, SQLAlchemy 2.0, Pydantic 2.x |
| Auth | JWT (PyJWT) in an httpOnly cookie + bcrypt |
| Rate Limiting | slowapi |
| Database | SQLite (dev) / PostgreSQL 16 (prod) |
| ML | scikit-learn, scipy, pandas, numpy, joblib |
| Webcam | MediaPipe Face Landmarker (`@mediapipe/tasks-vision`), in-browser |
| CI/CD | GitHub Actions, Docker Compose, pytest |
| Migrations | Alembic |

## Cognitive Load Signals

| Signal | Source | What It Measures |
|--------|--------|-----------------|
| Compile errors | Code evaluation | Syntax understanding |
| Wrong answers | Test runner | Conceptual gaps |
| Typing pauses | Keystroke timing (inter-key interval mean, median, p90, long pauses) | Hesitation / thinking |
| Time to first keystroke | Editor | Reading / planning |
| Idle time, tab switches | Activity and page visibility | Disengagement / off-task |
| Runs without changes | Run button | Stuck / trial and error |
| Delete ratio | Keystroke metrics | Uncertainty / backtracking |
| Hint requests | UI interaction | Help-seeking behavior |
| Face presence | Webcam | Attention / engagement |
| Gaze dispersion | Webcam | Visual search / confusion |
| Blink rate | Webcam (EAR, per-person baseline) | Fatigue / cognitive effort |
| Head motion | Webcam (head-pose angular speed) | Restlessness / frustration |

## Problem Bank

105 problems over 12 skills and 5 difficulty levels, stored as data in
`backend/content/` (`skills.yaml` plus one YAML file per unit under `problems/`).
Each item has a `version`, `skills[]`, `prerequisites[]`, `difficulty`, visible
`test_cases`, at least two `hidden_tests` and a `reference_solution` annotated
with `// SUBGOAL:` comments. Hidden tests and reference solutions are never sent to
clients; a hidden failure reports only its number and the error type.

`app/content.py` validates the bank when the app starts (unknown skills,
prerequisite cycles, duplicate ids and missing expected values are errors).
To add an item, write it in a unit file without hidden `expected` values and run
`python scripts/fill_expected.py` to compute them from the reference solution;
`--check` verifies they are in sync. `tests/test_grader.py` runs every reference
solution through the real grader, so an unsolvable item fails CI. Bump an item's
`version` whenever its task or tests change: submissions record it.

Each item can also be practised as a **worked example**, a **step-by-step subgoal
walkthrough**, a **Parsons problem**, a **completion problem** or a **faded example**
(`app/item_types.py`), all built from the SUBGOAL comments in its reference
solution. `GET /problems/{id}/as/{type}?session_id=...` returns the view and logs
that the learner saw it.

### Python

Learners can switch the tutor to **Python** with the language picker above the problem.
Python items live in `content/problems/python.yaml` (`language: python`, `# SUBGOAL:`
comments) and work with every item type. "Run tests" runs the visible tests in the
browser with [Pyodide](https://pyodide.org) (a Web Worker, loaded once; `npm run dev`
and `npm run build` copy it into `public/pyodide/`). Submissions are graded on the
server like JavaScript ones: the runner (or, in local development, the API) runs
`python3 -I -B` with `runner/sandbox.py` prepended, an audit-hook sandbox that blocks
file writes, sockets, subprocesses and native-module imports. Both sides use
`runner/harness.py` (`frontend/public/python/harness.py` is a copy a test keeps in step).
The runner image installs `python3`; set `PYTHON` to use another interpreter.

## Running a study

The study materials are in `docs/study/`:

- `power_analysis.md`, `preregistration.md` and `OSF_SUBMISSION.md` (how to register it);
- `irb_protocol.md` and `irb/` (form guide, recruitment, debriefing, printable instruments);
- `pilot_plan.md` and `PILOT_ON_A_LAPTOP.md`: a pilot needs no hosting.
  `deploy/pilot/pilot.sh setup` then `up` runs a locked-down copy on one laptop;
- `configs/two_arm.json`, the recommended experiment.

Experiments can be managed from the command line (`python -m app.cli experiment-create
--name … --config docs/study/configs/two_arm.json`, `experiments`, `experiment-active`,
`export-participants`, `staff`, `instruments`). The analyses are scripts in `analysis/`,
run on the de-identified export (`export-participants`, or
`GET /experiments/{id}/participants.csv` with the researcher role):

```bash
pip install -r analysis/requirements.txt
python analysis/power.py                                  # sample-size tables
python analysis/simulate.py --n 40 --out sim.csv          # synthetic participants for a dry run
python analysis/pilot.py participants.csv --out pilot.md  # instrument check
python analysis/primary.py participants.csv --control control --out report.md  # preregistered analysis
```

Data retention: `python -m app.cli purge --inactive-days 365` lists learner accounts
inactive for a year; add `--yes` to delete them with all their data.

## Project Structure

```
adaptive-load-tutor/
├── .github/workflows/ci.yml          # CI pipeline
├── .env.example                       # Environment variable template
├── docker-compose.yml                 # One-command deployment
├── backend/
│   ├── requirements.txt               # Production dependencies
│   ├── requirements-dev.txt           # Test dependencies (pytest, httpx)
│   ├── pytest.ini
│   ├── alembic.ini
│   ├── alembic/                       # Database migrations
│   └── app/
│       ├── main.py                    # FastAPI app + lifespan + rate limiting
│       ├── auth.py                    # JWT + bcrypt authentication
│       ├── models.py                  # 8 ORM models (UTC-aware datetimes)
│       ├── schemas.py                 # Pydantic request/response schemas
│       ├── crud.py                    # Database operations
│       ├── db.py                      # Engine + session factory (SA 2.0 style)
│       ├── settings.py                # Pydantic settings (env vars)
│       ├── features.py                # Load aggregation + heuristic scoring
│       ├── ml_inference.py            # ML model loading + prediction + hot-swap
│       ├── content.py                 # YAML bank loader + validation
│       ├── problems.py                # bank accessors (from content/)
│       ├── reference_solutions.py     # server-side reference solutions
│       ├── sequencer.py               # Adaptive problem selection + JS eval
│       ├── ab_testing.py              # A/B experiment engine
│       └── routers/
│           ├── auth_router.py         # register, login, /me, /me/solved
│           ├── problems_router.py     # list, detail, next, submit
│           ├── analytics_router.py    # sessions, aggregate, timeline, correlations
│           ├── experiments_router.py  # create, results (+ chi-squared p-value)
│           ├── study_router.py        # pre-test, learning phase, post-test, SUS, retention
│           └── admin_router.py        # retrain, retrain/status
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx             # Root layout with AuthProvider
│   │   │   ├── page.tsx               # Entry point (auth gate + ErrorBoundary)
│   │   │   └── dashboard/page.tsx     # Analytics dashboard
│   │   ├── components/
│   │   │   ├── Tutor.tsx              # Main tutor UI (loads persistent solved IDs)
│   │   │   ├── CodeEditor.tsx         # CodeMirror 6: syntax markers + keystroke metrics
│   │   │   ├── LoadGauge.tsx          # SVG cognitive load gauge
│   │   │   ├── WebcamFeatures.tsx     # Webcam integration (consent-gated)
│   │   │   ├── ErrorBoundary.tsx      # Catches runtime errors gracefully
│   │   │   ├── ProblemDescription.tsx
│   │   │   ├── ProblemSidebar.tsx
│   │   │   ├── HintPanel.tsx
│   │   │   ├── AuthModal.tsx
│   │   │   ├── Navbar.tsx
│   │   │   └── dashboard/             # 5 analytics chart components
│   │   ├── context/AuthContext.tsx
│   │   └── lib/
│   │       ├── api.ts
│   │       ├── faceMeshProcessor.ts
│   │       └── types.ts
│   └── src/__tests__/                 # Jest unit tests
├── ml/
│   ├── train_config.yaml              # Model hyperparameters
│   ├── generate_synthetic_data.py     # Bootstrap 600 training samples
│   ├── export_training_data.py        # Database → CSV, via backend/app/training_data.py
│   ├── train.py                       # Candidates, LOPO evaluation, ablation, SHAP, artifacts
│   ├── evaluation.py                  # Participant-grouped splits, MAE/r/AUC/ECE, cluster bootstrap
│   ├── temporal.py                    # Small temporal CNN over the 3-min sequence (numpy)
│   ├── registry.py                    # Versioned models + manifest (shadow / production)
│   └── tests/                         # ml tests (gradient check, metrics, end-to-end train.py)
│   └── artifacts/                     # Saved models + reports + plots
└── docs/
    ├── architecture.md
    ├── RESEARCH_PROTOCOL.md
    └── diagrams/
```

## API Reference

Full interactive docs at **http://localhost:8000/docs**

### Auth
| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/auth/register` | Create account → JWT |
| POST | `/auth/login` | Login → JWT |
| GET | `/auth/me` | Current user info |
| GET | `/auth/me/solved` | Problem IDs solved across all sessions |

### Tutoring
| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/sessions` | Create/update session |
| POST | `/events/batch` | Ingest telemetry (120 req/min limit); payloads validated per event |
| GET | `/events/schema` | The versioned telemetry event schema (JSON Schema, public) |
| POST | `/webcam/batch` | Ingest webcam features (60 req/min limit) |
| POST | `/labels/effort` | Legacy effort rating 1–7 (30 req/min limit) |
| POST | `/labels/paas` | Experience-sampling response: Paas 1–9 mental effort (or a skip), the prompt time and the window it covers |
| GET | `/load/{session_id}` | Get cognitive load estimate |
| GET | `/problems` | List all problems |
| GET | `/problems/{id}` | Problem detail with hints |
| GET | `/problems/{id}/as/{type}?session_id=` | The problem as a worked example, walkthrough, Parsons, completion, faded or full problem (logged) |
| GET | `/problems/next/{session_id}` | Adaptive next problem |
| POST | `/problems/submit` | Submit + evaluate solution; updates per-skill mastery and rewards open policy decisions |
| POST | `/policy/decide` | Next instructional move (worked example, Parsons, subgoals, hint, harder, continue) from load × mastery; logged with its propensity |
| POST | `/policy/decisions/{id}/response` | Whether the learner took the suggested move |
| GET | `/me/mastery` | The learner's mastery per skill (Elo) |
| POST | `/tutor/ask` | LLM tutor: a hint or explanation at the load × mastery scaffolding level (LLM arm only; 20/min; logged) |
| POST | `/tutor/responses/{id}/rating` | Whether the learner found a tutor reply helpful |
| GET | `/tutor/log` | Researchers: every tutor turn with its guardrail outcome |

### Consent & privacy
| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/consent/document` | The current consent document and choices (public) |
| GET/POST | `/me/consent` | Read or record the participant's consent choices |
| GET | `/me/data` | Download everything stored about the participant (JSON) |
| DELETE | `/me/data` | Delete the participant's study data (`?include_account=true` also deletes the account) |

### Analytics & Research
| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/analytics/aggregate` | Global stats (sessions, events, mean load) |
| GET | `/analytics/sessions` | Session summaries with mean load |
| GET | `/analytics/sessions/{id}/timeline` | Load over time for a session |
| GET | `/experiments/{id}/participants.csv` | One de-identified row per participant (scores, item correctness, gain, TLX, SUS) for `analysis/` |
| GET | `/instructor/hotspots?days=90` | Instructor+: items that overload many learners, worst first, with reasons and suggested fixes. Items with fewer than 5 learners are withheld |
| GET | `/analytics/policy` | Logged policy decisions and rewards, with IPS / SNIPS off-policy value estimates |
| GET | `/analytics/feature_correlations` | Pearson r per feature vs effort |
| GET | `/analytics/ab_results` | Variant comparison across all experiments |
| GET | `/analytics/anchor?experiment_id=` | Objective anchor: estimated load and Paas effort on known-hard vs known-easy trials, within person (mean difference, dz, p, AUC) |
| GET | `/analytics/problem_load` | Load per problem (`?experiment_id=` splits it by arm): the dashboard heatmap |
| GET | `/analytics/export/csv` | Stream all events as CSV |
| GET | `/experiments` | All experiments with participant counts |
| POST | `/experiments` | Create an A/B experiment: `{"variants": {"control": {"sequencing": "fixed", "show_load": false}, "adaptive": {"sequencing": "ml"}}}` |
| PATCH | `/experiments/{id}` | Start or stop it (`{"active": false}`) |
| GET | `/experiments/{id}/results` | Per arm: participants, sessions, exposures, submissions, chi-squared p-value; in a study, mean pre/post/retention scores, normalized learning gain (95% CI) and SUS; balance checks |

Each learner is assigned to one arm per experiment, on their first session while it runs, balanced
across arms. The arm sets how the next problem is chosen (`fixed`, `heuristic` or `ml`) and whether
the load gauge is shown. Every time an arm takes effect, an exposure row is logged. Details are in
`backend/app/experiments.py`.

The **researcher dashboard** (`/dashboard`) shows, for the selected experiment, each arm's learning
gain with its 95% confidence interval, and three balance checks: a sample-ratio-mismatch test of arm
sizes against their weights, participants per arm within each pre-test stratum, and the largest
pre-test difference between arms (Hedges' g, judged by What Works Clearinghouse thresholds). A
heatmap shows the estimated load per problem and arm. See `backend/app/research.py`.

### Effort labels (experience sampling)
While learners work, the tutor asks for a **Paas 1–9 mental-effort rating** every ~3 minutes (only
while they are active), after each solved problem (unless it asked under a minute ago), and whenever
they click "Rate my effort". The prompt doesn't take focus and closes as a skip after a minute.
Each rating describes the 1–3 minutes before the prompt *appeared*; `/analytics/feature_correlations`
uses exactly that stretch (`backend/app/labels.py`), and the training export takes the model features
(below) at the moment it ends. Old 1–7 slider labels are pooled on a 0–1 scale with their original
10 s window.

### Model features
Every load estimate, and every training row, uses the same features from `backend/app/load_features.py`:
the window features over the last **10 s, 60 s and 3 min**, and each of them **z-scored against the
learner's own baseline**: their first 3 active minutes (from their earliest session), using only data
up to the moment being estimated. Typing pauses differ several-fold between people; the z-scores say
how this learner compares with their usual self. Counts are compared as rates per 10 s, a 0 in a mean
(no typing, no face) counts as not measured, z is clipped to ±5 with a minimum spread per feature, and
`baseline_ready` is 0 (all z-scores 0) for the first active minute. The 10 s features keep their old
names, so the heuristic and older models still work. `ml/export_training_data.py` and
`POST /admin/retrain` both write rows through `backend/app/training_data.py`, with a `participant`
column for leave-one-participant-out evaluation.

### Training and evaluation
`ml/train.py` scores every candidate with **leave-one-participant-out** cross-validation (grouped
10-fold above 40 people), so the numbers say how the model does on people it has never seen:
gradient boosting, random forest and ridge on the window features, and a small causal **temporal
CNN** on the 3-minute sequence of 10 s features before each label (`ml/temporal.py`; reported for
comparison, not deployed). Metrics: MAE (1–7 points), Pearson r, AUC for high vs low effort, and
expected calibration error of the 0–1 load score, each with a 95% interval from a bootstrap over
participants. With the best model it runs an **ablation** (telemetry only vs plus webcam, and the
old 10 s raw features vs the full set), refits on all data, and writes **SHAP** values and a
calibration plot. Everything lands in `ml/artifacts/evaluation_report.json`.

### Objective anchor
With `"anchor_pairs": 2` in a study config, each participant's learning phase starts with known-easy
(difficulty 1) and known-hard (difficulty 4) problems in counterbalanced order (ABBA or BAAB),
the same in every arm. A trial ends when solved or after 4 minutes, when the learner can move on.
`/analytics/anchor` and the dashboard then show whether estimated load is higher on the hard trials
within each person: evidence of validity that doesn't rest on self-report. See `backend/app/anchor.py`.

### Study flow
Add a `study` block to an experiment's config to run it as a study:
`{"variants": {...}, "study": {"learning_minutes": 20, "retention_days": 7}}` (`retention_days` is
optional). Every consenting learner then goes through, in order: a **pre-test** → the tutor for at
least `learning_minutes` (the **learning phase**, which they end themselves) → **NASA-TLX** about the
learning phase → a **post-test** → the
**System Usability Scale** → and, if set, a **retention test** that opens `retention_days` later.
The server enforces the order: tutoring sessions only start during the learning phase.

The tests are six code-tracing questions in three isomorphic forms
(`backend/app/study_instruments.py`); pre and post forms are counterbalanced per learner, form C is
the retention test, and a test runs every snippet with Node to check the answer key. Learners are
never told their scores. The pre-test score band is the randomisation stratum, so prior knowledge is
balanced across arms.

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/study/state` | The learner's current step |
| GET / POST | `/study/assessment` | The current test's questions (no answers) / submit answers |
| POST | `/study/learning/finish` | End the learning phase (after the minimum time) |
| GET / POST | `/study/sus` | SUS statements / submit ten 1–5 ratings |

### Admin
| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/admin/retrain` | Start a background training job (the new model becomes the shadow) |
| GET | `/admin/retrain/status` | Latest job, and the production and shadow versions |
| GET | `/admin/retrain/jobs/{id}` | One training job |
| GET | `/admin/models` | Registered versions with metrics, and the shadow vs production comparison |
| POST | `/admin/models/{version}/promote` | Serve this version (synthetic-data models are refused) |
| PUT | `/admin/models/shadow` | Set or clear the shadow model: `{"version": "..."}` or `null` |

## Roles and Security

| Role | Can |
|------|-----|
| `student` | Use the tutor; read and write only their own sessions |
| `instructor` | Everything a student can, plus `/instructor/hotspots` (class aggregates only, never one learner's data) |
| `researcher` | Everything an instructor can, plus `/analytics/*` and `/experiments/*` (the dashboard) |
| `admin` | Everything, plus `/admin/*` (retraining, granting roles via `PUT /admin/users/{id}/role`) |

Registration always creates a student. Create the first admin with
`python -m app.cli set-role <email> admin`.

### On-device privacy mode

Learners can keep the webcam on their device: face tracking and the load estimate then
run in the browser (the model is fetched as JSON from `/on-device/model`), and the server
refuses any webcam upload for the session. Effort ratings personalize the estimate on
the device. Learners can opt in to share two clipped, noised calibration numbers, which
the server averages into a shared starting point once 5 learners have contributed. See
[docs/PRIVACY_MODE.md](docs/PRIVACY_MODE.md).

### LLM tutor

An optional "AI tutor" panel gives hints and explains errors with Claude. How much it
says depends on the learner's load and mastery (a nudge, a hint, or the next step), and it
never gives the full solution: the model never sees the reference solution, and every reply
is checked (no entry-function definition, a code budget per level, no large overlap with the
reference) before it is shown, falling back to the item's authored hint. Every turn is logged
in `tutor_responses`; researchers can audit it at `GET /tutor/log`. It is an experiment arm:
set `"tutor": "llm"` on a variant and `LLM_TUTOR_ENABLED=true` with `ANTHROPIC_API_KEY` on the
server. See [docs/LLM_TUTOR.md](docs/LLM_TUTOR.md).

### Inside an LMS (LTI 1.3)

The tutor can be added to Canvas, Moodle or any LTI 1.3 platform. Learners launch it from
the course and arrive signed in, then see the usual consent screen. LMS instructors get
the `instructor` role. Endpoints: `/lti/login`, `/lti/launch`, `/lti/jwks` and
`/lti/config`. Register a platform with `python -m app.cli lti-add-platform`. See
[docs/LTI.md](docs/LTI.md) for setup and the security checks a launch goes through.

### Deploying

The frontend goes on Vercel (production from `master`, a preview per pull request). The
API, the sandboxed runner and Postgres go on Fly.io, and a GitHub workflow deploys them
after CI passes. The frontend proxies the API at `/api`, so the login cookie is
first-party. The hosted runner firewalls its own outgoing traffic and drops privileges.
`node deploy/smoke.mjs <url>` checks a live site. See
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

Production (`ENV=production`) refuses to start unless `SECRET_KEY` is a random
value of 32+ characters, grading uses the sandboxed runner
(`GRADER_BACKEND=runner` with a `RUNNER_TOKEN`) and every allowed origin is https. See `.env.example`.

## Open science

Learners who opt in (a separate, optional consent item) can be included in a de-identified open
dataset: `python -m app.cli release --out DIR`. `ml/reproduce.ipynb` re-runs the load-model
evaluation from a release. See [docs/open_science/](docs/open_science/README.md) for the datasheet,
the model card and the release checklist.

## Accessibility

Every page passes an axe-core WCAG 2.1 AA audit in the e2e suite. In the editor, Tab indents;
press **Esc then Tab** to leave it, or **Ctrl+M** to make Tab move focus. `prefers-reduced-motion`
is respected. See [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) for what is checked and what
still needs a manual audit. The screen-reader pass has a step-by-step script:
[docs/SCREEN_READER_TEST.md](docs/SCREEN_READER_TEST.md).

## Running Tests

```bash
# Backend (needs Node.js on PATH for the grader tests)
cd backend
pip install -r requirements-dev.txt
pytest -v

# Backend lint and types
ruff check . && mypy app

# Frontend
cd frontend
npm run lint
npm run typecheck
npm test

# Sandboxed runner
cd runner && npm test

# End-to-end (starts the API and a production frontend build)
cd e2e && npm install && npx playwright install chromium && npm test
```

## Research Design

This system supports formal A/B studies comparing adaptive vs. static tutoring. See [docs/RESEARCH_PROTOCOL.md](docs/RESEARCH_PROTOCOL.md) for:
- Between-subjects study design (Control / Heuristic / ML / Full-Adaptive variants)
- Measures: learning gain, time-to-correct, completion rate, hint usage
- Statistical analysis: chi-squared significance on A/B results, Pearson correlations
- IRB considerations and privacy safeguards

## Ethics & Privacy

- **Informed consent first** — a versioned consent screen with separate opt-in choices for taking part, telemetry and webcam; nothing is recorded before it, and narrowing consent applies to past sessions too
- **Export and deletion** — participants can download or delete their data (and account) from the Privacy & data page
- **No raw video stored** — face tracking runs in the browser; a self-view shows whenever the camera is on
- **Feature-only transmission** — a few numeric values per 2-second window; the event schema rejects unknown fields, so code and free text can't slip into telemetry
- **Anonymized sessions** — random UUIDs, no PII in telemetry
- **Data minimization** — designed for IRB-compatible research deployment

## Troubleshooting

| Issue | Solution |
|-------|---------|
| `OSError: [Errno 22] Invalid argument` on startup | OneDrive placeholder files: run `.venv\Scripts\pip install --force-reinstall anyio websockets` |
| `no such table` / `no such column` | Run `alembic upgrade head` in `backend/`. A pre-Alembic SQLite DB can be deleted, or marked as current with `alembic stamp head` |
| Port 3000 already in use | Run `Stop-Process -Id <pid> -Force` or use `npm run dev -- --port 3001` |
| `Cannot find module 'tailwindcss'` | Run `npm install` in frontend/ |
| `Failed to fetch` on login | Ensure backend is running on port 8000 |
| `passlib` / bcrypt errors on Python 3.13 | Already fixed — uses `bcrypt` directly |
| Turbopack config warning | Already fixed — `turbopack: {}` in next.config.mjs |

## Author

**Alex Chidera Umeasalugo**
Undergraduate Computer Science Researcher
Grambling State University
Interests: AI for Education, Intelligent Tutoring Systems, Human-Centered AI, Distributed Systems

## License

This project is for academic and research purposes.
