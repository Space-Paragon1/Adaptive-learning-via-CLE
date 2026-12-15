#!/usr/bin/env node
// Post-deploy smoke test (docs/DEPLOYMENT.md). Usage: node deploy/smoke.mjs https://tutor.example.edu
// Checks the page, the API behind /api, a first-party login cookie, the CSRF Origin check,
// then deletes the throwaway account it made. Exits non-zero on the first failure.
const base = (process.argv[2] || process.env.SMOKE_URL || "").replace(/\/+$/, "");
if (!/^https?:\/\//.test(base)) {
  console.error("usage: node deploy/smoke.mjs <frontend URL>");
  process.exit(2);
}
const origin = new URL(base).origin;
let cookie = "";

async function call(method, path, { body, headers = {} } = {}) {
  const res = await fetch(`${base}${path}`, {
    method,
    redirect: "manual",
    headers: {
      ...(body ? { "Content-Type": "application/json" } : {}),
      ...(cookie ? { Cookie: cookie } : {}),
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  return res;
}

function check(ok, what) {
  if (!ok) {
    console.error(`FAIL ${what}`);
    process.exit(1);
  }
  console.log(`ok   ${what}`);
}

const page = await call("GET", "/");
check(page.status === 200 && (page.headers.get("content-type") || "").includes("text/html"), "frontend serves the page");

const health = await call("GET", "/api/health");
check(health.status === 200 && (await health.json()).ok === true, "API reachable at /api");

const email = `smoke-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
const reg = await call("POST", "/api/auth/register", {
  body: { email, password: `smoke-${Math.random().toString(36).slice(2)}`, display_name: "Smoke test" },
  headers: { Origin: origin },
});
check(reg.status === 200, `register a throwaway account (${reg.status})`);
const setCookie = reg.headers.get("set-cookie") || "";
const token = /alt_token=[^;]+/.exec(setCookie);
check(Boolean(token), "the API sets the auth cookie through the proxy");
check(!/domain=/i.test(setCookie), "the cookie is host-only on the frontend's domain");
if (base.startsWith("https://")) check(/;\s*secure/i.test(setCookie), "the cookie is Secure");
cookie = token[0];

const me = await call("GET", "/api/auth/me");
check(me.status === 200 && (await me.json()).email === email, "the cookie logs the account in");

const forged = await call("POST", "/api/sessions", {
  body: { session_id: "smoke" },
  headers: { Origin: "https://evil.example.com" },
});
check(forged.status === 403, "a cross-site request is rejected");

const del = await call("DELETE", "/api/me/data?include_account=true", { headers: { Origin: origin } });
check(del.status === 200, "the throwaway account is deleted");
console.log("smoke test passed");
