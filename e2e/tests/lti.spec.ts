import { execFileSync } from "node:child_process";
import { createServer, type Server } from "node:http";
import { generateKeyPairSync, sign } from "node:crypto";
import type { AddressInfo } from "node:net";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { API_PORT, dbFile } from "../playwright.config";

// A fake LMS: it publishes a JWKS and answers the OIDC auth request the way a real
// LTI 1.3 platform does, with a page that posts a signed id_token back to the tool.
const CLIENT_ID = "e2e-client";
const DEPLOYMENT = "e2e-deployment";
const CLAIM = "https://purl.imsglobal.org/spec/lti/claim/";
const ROLE = {
  learner: "http://purl.imsglobal.org/vocab/lis/v2/membership#Learner",
  instructor: "http://purl.imsglobal.org/vocab/lis/v2/membership#Instructor",
};

const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const b64url = (b: Buffer | string) => Buffer.from(b).toString("base64url");

function idToken(claims: object): string {
  const data = `${b64url(JSON.stringify({ alg: "RS256", typ: "JWT", kid: "e2e" }))}.${b64url(JSON.stringify(claims))}`;
  return `${data}.${b64url(sign("RSA-SHA256", Buffer.from(data), privateKey))}`;
}

let server: Server;
let issuer: string;

test.beforeAll(async () => {
  server = createServer((req, res) => {
    const url = new URL(req.url ?? "/", issuer);
    if (url.pathname === "/jwks") {
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ keys: [{ ...publicKey.export({ format: "jwk" }), kid: "e2e", alg: "RS256", use: "sig" }] }));
      return;
    }
    if (url.pathname === "/auth") {
      // The login hint names the user and their role, e.g. "instructor-17".
      const q = url.searchParams;
      const hint = q.get("login_hint") ?? "";
      const now = Math.floor(Date.now() / 1000);
      const token = idToken({
        iss: issuer, aud: CLIENT_ID, sub: hint, iat: now, exp: now + 300, nonce: q.get("nonce"),
        name: hint.startsWith("instructor") ? "Prof E2E" : "LMS Learner",
        [CLAIM + "version"]: "1.3.0",
        [CLAIM + "message_type"]: "LtiResourceLinkRequest",
        [CLAIM + "deployment_id"]: DEPLOYMENT,
        [CLAIM + "resource_link"]: { id: "unit-1" },
        [CLAIM + "roles"]: [hint.startsWith("instructor") ? ROLE.instructor : ROLE.learner],
      });
      res.setHeader("content-type", "text/html");
      res.end(`<form method="post" action="${q.get("redirect_uri")}">
        <input type="hidden" name="id_token" value="${token}">
        <input type="hidden" name="state" value="${q.get("state")}">
        </form><script>document.forms[0].submit()</script>`);
      return;
    }
    res.statusCode = 404;
    res.end();
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  issuer = `http://localhost:${(server.address() as AddressInfo).port}`;
  execFileSync("python", [
    "-m", "app.cli", "lti-add-platform", "--name", "E2E LMS", "--issuer", issuer, "--client-id", CLIENT_ID,
    "--deployment-id", DEPLOYMENT, "--auth-login-url", `${issuer}/auth`, "--jwks-url", `${issuer}/jwks`,
  ], { cwd: path.join(__dirname, "..", "..", "backend"), env: { ...process.env, DATABASE_URL: `sqlite:///${dbFile}` } });
});

test.afterAll(() => new Promise<void>((resolve) => server.close(() => resolve())));

/** What the LMS does when someone clicks the tool's link: start the OIDC login. */
async function launchFromLms(page: Page, who: string) {
  const login = new URL(`http://localhost:${API_PORT}/lti/login`);
  login.search = new URLSearchParams({
    iss: issuer, login_hint: who, client_id: CLIENT_ID, lti_deployment_id: DEPLOYMENT,
    target_link_uri: `http://localhost:${API_PORT}/lti/launch`,
  }).toString();
  await page.goto(login.toString());
}

async function consent(page: Page) {
  await page.getByLabel("I am 18 or older.").check();
  await page.getByLabel("I agree to take part in this study.").check();
  await page.getByRole("button", { name: "I agree" }).click();
}

test("an LMS launch signs the learner in; consent is still asked", async ({ page }) => {
  const who = `learner-${Date.now()}`;
  await launchFromLms(page, who);
  // Signed in without a password, but launching from the LMS is not consent to the study.
  await expect(page.getByRole("button", { name: "I agree" })).toBeVisible();
  await consent(page);
  await expect(page.getByLabel("Code editor")).toBeVisible();
  await expect(page.getByRole("link", { name: "Class hotspots" })).toHaveCount(0);

  // The next launch finds the same account: no second consent.
  await page.context().clearCookies();
  await launchFromLms(page, who);
  await expect(page.getByLabel("Code editor")).toBeVisible();
});

test("an LMS instructor gets the instructor view", async ({ page }) => {
  await launchFromLms(page, `instructor-${Date.now()}`);
  await consent(page);
  await page.getByRole("link", { name: "Class hotspots" }).click();
  await expect(page.getByRole("heading", { name: "Class hotspots" })).toBeVisible();
});
