# Deployment

The hosted setup puts the frontend on **Vercel** and the API, the sandboxed runner and
Postgres on **Fly.io**. Every pull request gets a **preview** of the frontend. Secrets
live on the platforms, never in the repository.

```
browser ──https──▶ Vercel (Next.js)  ── /api/* rewrite ──▶ Fly: API (FastAPI) ──6PN──▶ Fly: runner
                                                              │                  (no public IP,
                                                              ▼                   no egress)
                                                         Fly: Postgres
```

Files involved:

| file | what it does |
|---|---|
| `deploy/fly/api.toml` | the API app: production env, health check, release-time migrations, a volume for trained models |
| `deploy/fly/runner.toml` | the runner app: built from the `hosted` stage, private address only |
| `runner/hosted-entrypoint.sh` | firewalls the runner's outgoing traffic, then drops privileges |
| `frontend/next.config.mjs` | the `/api/*` rewrite when `API_PROXY_TARGET` is set |
| `.github/workflows/deploy.yml` | deploys the runner, then the API, after CI passes on master, then runs the smoke test |
| `deploy/smoke.mjs` | the post-deploy smoke test |

## Why the API sits behind `/api`

Browsers increasingly block third-party cookies. If the page were on `vercel.app` and
the API on `fly.dev`, the login cookie would be third-party and logins would silently
fail. So the frontend is built with `NEXT_PUBLIC_API_BASE=/api` and
`API_PROXY_TARGET=https://<api>.fly.dev`. Every API call goes to the page's own domain,
and Vercel forwards it. The cookie is then first-party, host-only and `SameSite=Lax`.
The CSRF Origin check sees the frontend's own origin.

## Why the runner firewalls itself

Under docker compose the runner sits on an internal-only network. Fly runs each app in
its own VM, which always has outbound internet. So the `hosted` image stage starts as
root only long enough to do three things:

1. It sets `iptables`/`ip6tables` so that every new outgoing connection is dropped.
   Loopback and replies to inbound requests are still allowed. This blocks the internet,
   Fly's metadata service and every other app on the private network.
2. It checks that an outgoing connection now fails. If one succeeds, or the firewall
   can't be set up, the runner **refuses to start**.
3. It `exec`s the server as the `node` user. That process has an empty capability set,
   an empty bounding set and `no-new-privileges`.

Learner code then runs under Node's permission model inside that process, as it does
locally. CI builds this stage and checks the result:

- the server runs as uid 1000 with no capabilities;
- `fetch("https://example.com")` fails;
- every reference solution still grades through it;
- without `NET_ADMIN` the runner won't start.

The runner also has **no public IP**. The API reaches it at
`http://<runner>.flycast:8080` with `RUNNER_TOKEN`.

## Rate limits behind proxies

Behind Vercel and Fly's edge, the TCP peer is a proxy. Without a fix, every learner would
share one rate-limit bucket. Set `TRUSTED_PROXY_HOPS=2`. The client is then the second
X-Forwarded-For entry from the right: Vercel writes the real client IP, and Fly appends
Vercel's. Entries further left come from the client and are ignored.

Residual risk: someone who calls the `fly.dev` URL directly, bypassing Vercel, can choose
the entry that is used as their key, so they can dodge per-IP limits. They still need a
valid login for anything that writes data.

## Progress so far (paused 2026-12-15, resume January 2027)

The first deploy was started and paused for budget. Where it stopped:

- **Done:** flyctl installed and logged in; apps `adaptive-tutor-api` and
  `adaptive-tutor-runner` created in region `iad` (the names and region in `deploy/fly/`);
  the runner got its private address and `RUNNER_TOKEN`, was deployed, and then scaled to
  zero machines so it costs nothing while paused.
- **Not done:** the volume, the database, the API's secrets and deploy (step 2 below,
  apart from `fly apps create`), Vercel (step 3), continuous deployment (step 4).

To resume:

1. Set a fresh runner token, since the old one was only kept in a terminal window, then
   bring the runner back (the deploy recreates its machines):
   ```sh
   RUNNER_TOKEN=$(openssl rand -hex 32)
   fly secrets set -a adaptive-tutor-runner RUNNER_TOKEN="$RUNNER_TOKEN"
   fly deploy runner --config ../deploy/fly/runner.toml
   ```
2. In the same terminal, carry on with step 2 from `fly volumes create`.

Rough running cost on Fly, always on: the API (shared-cpu-1x, 1 GB) about $6 a month, the
runner (512 MB) about $3 per machine, Managed Postgres `dev-256` $4, the volume a few
cents. Check Fly's pricing page before resuming; it changes.

## One-time setup

You need a Fly.io account (with `flyctl`) and a Vercel account. App names below are the
defaults in the toml files. If you change them, change `app` in both files and
`RUNNER_URL` in `api.toml`.

### 1. Runner

```sh
fly apps create adaptive-tutor-runner
fly ips allocate-v6 --private -a adaptive-tutor-runner      # private (Flycast) address only
RUNNER_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
fly secrets set -a adaptive-tutor-runner RUNNER_TOKEN="$RUNNER_TOKEN"
fly deploy runner --config ../deploy/fly/runner.toml
fly ips list -a adaptive-tutor-runner                       # must show no public addresses
```

### 2. Postgres and the API

```sh
fly apps create adaptive-tutor-api
fly volumes create ml_artifacts --size 1 --region iad -a adaptive-tutor-api
fly mpg create --name adaptive-tutor-db --region iad --plan dev-256   # Fly Managed Postgres
fly mpg list                                                         # note the cluster ID
fly mpg attach <CLUSTER_ID> -a adaptive-tutor-api                    # sets DATABASE_URL
fly secrets set -a adaptive-tutor-api \
  SECRET_KEY="$(openssl rand -hex 32)" \
  RUNNER_TOKEN="$RUNNER_TOKEN" \
  ALLOWED_ORIGINS="https://<your production domain>"
fly deploy . --config deploy/fly/api.toml --dockerfile backend/Dockerfile --ha=false
```

Managed Postgres is operated and backed up by Fly. `dev-256` is the smallest plan, enough
for a pilot; move to `basic` for a full study (`fly mpg plans`). The older unmanaged
`fly postgres create` also works, but then backups and upgrades are yours. `--ha=false`
keeps the API to one machine, since the model volume can be mounted by only one.

`postgres://` URLs from the platform are fine: the API switches them to its psycopg 3
driver. Production refuses to start without a strong `SECRET_KEY`, the sandboxed runner
with a token, and https-only allowed origins.

Optional secrets:

- `SENTRY_DSN`, for error reports;
- `METRICS_TOKEN`, to protect `/metrics`;
- `ALLOWED_ORIGIN_REGEX`, for previews (below);
- `LLM_TUTOR_ENABLED` and `ANTHROPIC_API_KEY`, for the LLM tutor arm (docs/LLM_TUTOR.md);
- `LTI_*`, for LMS launches (docs/LTI.md). Set `LTI_TOOL_URL=https://<your domain>/api`.

Then create the first admin. Register on the site, then run:

```sh
fly ssh console -a adaptive-tutor-api -C "python -m app.cli set-role <email> admin"
```

### 3. Frontend on Vercel

Import the repository in Vercel, with **Root Directory** `frontend` and the Next.js
framework preset. Set these environment variables:

| variable | Production | Preview |
|---|---|---|
| `NEXT_PUBLIC_API_BASE` | `/api` | `/api` |
| `API_PROXY_TARGET` | `https://adaptive-tutor-api.fly.dev` | a staging API (recommended) or the same |
| `NEXT_PUBLIC_SENTRY_DSN` | optional | optional |

Set the production branch to `master`. Vercel then deploys production from master and a
**preview for every pull request**, with its URL posted on the PR. For previews to log
in, allow their origins on the API they talk to. Use an anchored regex:

```sh
fly secrets set -a adaptive-tutor-api \
  ALLOWED_ORIGIN_REGEX='^https://adaptive-tutor-[a-z0-9-]+-<team>\.vercel\.app$'
```

A staging API (a second copy of step 2 with its own database) keeps preview traffic out of
study data. Never point previews at the production database during a study.

### 4. Continuous deployment

In the GitHub repository settings:

- add the secret `FLY_API_TOKEN` (`fly tokens create deploy -x 999999h`);
- add the variable `PUBLIC_URL` (your production frontend URL).

From then on, each push to master that passes CI deploys the runner, then the API.
Migrations run once, as Fly's release command, before new machines start. The smoke test
then checks the live site:

- the page loads;
- `/api/health` answers;
- registering sets a host-only, Secure cookie through the proxy;
- the cookie logs the account in;
- a forged cross-site request is rejected;
- the throwaway account is deleted.

Without `FLY_API_TOKEN` the workflow skips and says so. You can run the smoke test
yourself at any time: `node deploy/smoke.mjs https://<your domain>`.

## Before real participants

- Put the IRB's hosting details into `docs/study/irb_protocol.md` section 4: region,
  encryption at rest and backups. Fly Postgres backups are your responsibility unless you
  use the managed offering.
- Check the gate from the roadmap: a public demo URL, your own attempt to escape the
  sandbox on the hosted runner, and no unauthenticated data access.
- Schedule the retention purge: `python -m app.cli purge --inactive-days 365 --yes`.
