# Running the tutor inside an LMS (LTI 1.3)

The tutor is an LTI 1.3 tool. Learners and instructors open it from a link in Canvas,
Moodle or any other LTI 1.3 platform and arrive signed in. Their first launch creates an
account. Later launches find that account again.

## What it does

- **OIDC launch** (`app/lti.py`, `app/routers/lti_router.py`). The platform calls
  `/lti/login`, and the tool redirects to the platform's auth URL. The platform then posts
  a signed `id_token` to `/lti/launch`, and the tool checks:
  - the RS256 signature against the platform's published JWKS (cached for 10 minutes;
    an unknown `kid` refetches the keys at most every 30 s);
  - issuer, audience (`azp` when there are several), expiry (60 s leeway) and the nonce;
  - the LTI claims: version 1.3.0, a resource-link launch, a registered deployment and a
    resource link.
- **One-time login state.** Each login gets a random `state` and `nonce` that are valid
  for 10 minutes and spent on first use, even when the launch fails. The `state` is also
  set in a cookie, so a launch has to finish in the browser that started it.
- **Accounts.**
  - A platform user, identified by issuer and `sub`, is linked to one local account.
    Platform emails are never used to match existing accounts, so an LMS can't sign in as
    someone who registered here directly. The account has no usable password and no real
    email address.
  - LMS instructor, teaching-assistant, content-developer and administrator roles map to
    `instructor`, and every other role maps to `student`. LTI never grants `researcher` or
    `admin`, and it leaves those roles alone if an admin granted them here.
- **Consent still applies.** Launching from the LMS signs the learner in but is not consent
  to the study: they see the usual consent screen first. Deleting the account
  (`DELETE /me/data?include_account=true`) also removes the LMS link.

Not supported yet: Deep Linking (choosing items from the LMS), Assignment and Grade
Services (sending scores back) and Names and Role Provisioning. Each needs the tool's own
key, which `/lti/jwks` already publishes.

## Setting it up

1. Create the tool's key and point the API at it:

   ```bash
   cd backend
   python -m app.cli lti-keygen --out /secure/path/lti.pem
   # .env
   LTI_PRIVATE_KEY_PATH=/secure/path/lti.pem
   LTI_TOOL_URL=https://api.tutor.example.edu        # the API, as the LMS reaches it
   LTI_FRONTEND_URL=https://tutor.example.edu        # where learners land (default: first ALLOWED_ORIGINS)
   ```

2. Register the tool in the LMS. `GET /lti/config` lists the URLs it needs:

   | LMS field | Value |
   |-----------|-------|
   | OIDC login / initiation URL | `https://api.tutor.example.edu/lti/login` |
   | Redirect / launch URL (target link URI) | `https://api.tutor.example.edu/lti/launch` |
   | Public keyset / JWKS URL | `https://api.tutor.example.edu/lti/jwks` |

   - **Canvas:** Admin → Developer Keys → + LTI Key. Use the "Manual Entry" method and
     the privacy level "Public" (for names). Then install the key in a course or account
     with "Add App by Client ID".
   - **Moodle:** Site administration → Plugins → External tool → Manage tools. Configure
     a tool manually with LTI version "LTI 1.3", public key type "Keyset URL", and
     "Open in new window" as the default launch container.

3. Register the platform with the values the LMS shows you:

   ```bash
   python -m app.cli lti-add-platform --name "Canvas" \
     --issuer https://canvas.instructure.com --client-id 10000000000001 \
     --deployment-id 1:abc123 \
     --auth-login-url https://sso.canvaslms.com/api/lti/authorize_redirect \
     --jwks-url https://sso.canvaslms.com/api/lti/security/jwks
   python -m app.cli lti-platforms
   ```

   Repeat `--deployment-id` for each deployment allowed to launch the tool. A course-level
   install in Canvas, for example, has its own deployment.

## Opening in a new window, or embedded

**New window or tab (recommended).** The sign-in cookie belongs to the tool's own site,
so it works with the default `COOKIE_SAMESITE=lax`.

**Embedded in an iframe.** The browser treats the tool's cookies as third-party, so set
`COOKIE_SAMESITE=none` and `COOKIE_SECURE=true`, and serve everything over HTTPS. Even
then, browsers that block third-party cookies (Safari, and Chrome when the user turns
that on) will not keep the learner signed in, so prefer a new window.

## Testing

- `backend/tests/test_lti.py` runs launches against a fake platform with its own RSA key.
  It covers forged signatures, a wrong audience, issuer, nonce or deployment, replays,
  expired state, a launch finished in another browser, key rotation, role mapping, and
  the rule that LMS emails never link accounts.
- `e2e/tests/lti.spec.ts` drives a real browser through the whole flow, using a fake LMS
  that serves a JWKS and posts a signed `id_token` back to the tool.
