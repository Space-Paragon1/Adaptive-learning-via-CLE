import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, request, test, type Page } from "@playwright/test";
import { API_PORT, WEB_PORT, dbFile } from "../playwright.config";

const SOLUTIONS: Record<string, string> = {
  "Sum of Two Numbers": "function sum(a, b) { return a + b; }",
  "Maximum of Two": "function maxOfTwo(a, b) { return a > b ? a : b; }",
  "Absolute Value": "function absolute(n) { return n < 0 ? -n : n; }",
  "Even or Odd": "function isEven(n) { return n % 2 === 0; }",
  "Celsius to Fahrenheit": "function celsiusToFahrenheit(c) { return c * 9 / 5 + 32; }",
  "Is Prime": "function isPrime(n) { for (let i = 2; i * i <= n; i++) if (n % i === 0) return false; return n >= 2; }",
};

async function register(page: Page, email: string, { telemetry = true, expectTutor = true } = {}) {
  await page.goto("/");
  await page.getByRole("button", { name: "Register" }).click();
  await page.getByPlaceholder("Display Name").fill("E2E Student");
  await page.getByPlaceholder("Email").fill(email);
  await page.getByPlaceholder("Password").fill("password123");
  await page.getByRole("button", { name: "Create Account" }).click();

  // Informed consent comes before anything is recorded.
  const agree = page.getByRole("button", { name: "I agree" });
  await expect(agree).toBeDisabled();
  await page.getByLabel("I am 18 or older.").check();
  await page.getByLabel("I agree to take part in this study.").check();
  if (telemetry) await page.getByLabel("Collect interaction telemetry.").check();
  await agree.click();
  if (expectTutor) await expect(page.getByLabel("Code editor")).toBeVisible();
}

/** An API client logged in as a researcher (role set with the CLI, as in a real study). */
async function researcherApi() {
  const api = await request.newContext({
    baseURL: `http://127.0.0.1:${API_PORT}`,
    extraHTTPHeaders: { Origin: `http://localhost:${WEB_PORT}` },
  });
  const researcher = `researcher-${Date.now()}@example.com`;
  expect((await api.post("/auth/register", {
    data: { email: researcher, password: "password123", display_name: "R" },
  })).ok()).toBe(true);
  execFileSync("python", ["-m", "app.cli", "set-role", researcher, "researcher"], {
    cwd: path.join(__dirname, "..", "..", "backend"),
    env: { ...process.env, DATABASE_URL: `sqlite:///${dbFile}` },
  });
  return Object.assign(api, { email: researcher });
}

async function currentTitle(page: Page): Promise<string> {
  // The first problem served to a new learner is difficulty 1.
  for (const title of Object.keys(SOLUTIONS)) {
    if (await page.getByRole("heading", { name: title }).isVisible()) return title;
  }
  throw new Error("No known difficulty-1 problem is showing");
}

test("register, run tests locally, submit, and rate effort", async ({ page }) => {
  // Every event the real client sends must pass the server's schema.
  const batches: { dropped: number; rejected: unknown[] }[] = [];
  page.on("response", async (r) => {
    if (r.url().endsWith("/events/batch") && r.ok()) batches.push(await r.json());
  });

  const email = `student-${Date.now()}@example.com`;
  await register(page, email);

  // A first problem is served once the session exists.
  await expect(page.getByRole("main").getByRole("heading", { level: 2 }).first()).toBeVisible();
  const title = await currentTitle(page);
  const editor = page.getByLabel("Code editor");
  // No experiment running: the default experience shows the load gauge.
  await expect(page.getByRole("heading", { name: "Cognitive Load" })).toBeVisible();

  // A wrong answer in the browser runner: instant feedback, not a submission.
  await editor.fill(SOLUTIONS[title].replace(/return /, "return 0 && "));
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByText(/Local run: \d\/\d visible tests passed/)).toBeVisible();

  // An infinite loop is killed by the worker timeout instead of hanging the tab.
  await editor.fill(SOLUTIONS[title].replace(/\{/, "{ while (true) {} "));
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByText(/Timeout/)).toBeVisible({ timeout: 10_000 });

  // Going back to the problem text after starting to code is a re-read.
  await page.getByRole("heading", { name: title }).hover();
  await page.waitForTimeout(1_200);
  await editor.hover();

  // The correct solution passes locally and on the server.
  await editor.fill(SOLUTIONS[title]);
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByText(/Local run: (\d)\/\1 visible tests passed/)).toBeVisible();

  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByText(/Correct! \(\d+\/\d+ tests passed\)/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("submit-result")).toHaveAttribute("role", "status");
  await expect(page.getByRole("button", { name: "Next Problem" })).toBeVisible();

  // Rate effort on the Paas scale: the label must be accepted by the API.
  const labelResponse = page.waitForResponse((r) => r.url().endsWith("/labels/paas"));
  await page.getByRole("button", { name: "Rate my effort" }).click();
  const probe = page.getByRole("region", { name: "Effort check" });
  await probe.getByRole("button", { name: "6: Rather high mental effort" }).click();
  const label = await labelResponse;
  expect(label.status()).toBe(200);
  expect(label.request().postDataJSON()).toMatchObject({ rating_1_9: 6, trigger: "manual", window_ms: 60_000 });
  await expect(probe).toHaveCount(0);

  // The next problem loads and differs from the solved one.
  await page.getByRole("button", { name: "Next Problem" }).click();
  await expect(page.getByRole("heading", { name: title })).toHaveCount(0);

  // Let the last telemetry batch flush, then check nothing was rejected.
  await expect.poll(() => batches.length, { timeout: 5_000 }).toBeGreaterThan(0);
  await page.waitForTimeout(2_000);
  expect(batches.flatMap((b) => b.rejected)).toEqual([]);
  expect(batches.reduce((n, b) => n + (b as unknown as { ingested: number }).ingested, 0)).toBeGreaterThan(5);
});

test("without telemetry consent the tutor works and sends no events", async ({ page }) => {
  let eventPosts = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/events/batch")) eventPosts++;
  });
  await register(page, `student5-${Date.now()}@example.com`, { telemetry: false });
  await expect(page.getByRole("main").getByRole("heading", { level: 2 }).first()).toBeVisible();
  await page.getByLabel("Code editor").fill("function f() {}");
  await page.waitForTimeout(3_000);
  expect(eventPosts).toBe(0);
});

test("students don't see the research dashboard", async ({ page }) => {
  await register(page, `student2-${Date.now()}@example.com`);
  await expect(page.getByRole("link", { name: "Dashboard" })).toHaveCount(0);
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Researchers only" })).toBeVisible();
});

test("auth survives a reload via the httpOnly cookie", async ({ page, context }) => {
  await register(page, `student3-${Date.now()}@example.com`);
  const cookies = await context.cookies();
  const auth = cookies.find((c) => c.name === "alt_token");
  expect(auth?.httpOnly).toBe(true);
  expect(await page.evaluate(() => localStorage.getItem("alt_token"))).toBeNull();
  await page.reload();
  await expect(page.getByLabel("Code editor")).toBeVisible();
});

test("privacy page: webcam needs consent, data can be exported and deleted", async ({ page }) => {
  await register(page, `student4-${Date.now()}@example.com`);
  // Webcam was not consented to: the camera can run on this device only, sharing is locked.
  await expect(page.getByLabel("Enable")).toBeEnabled();
  await expect(page.getByRole("radio", { name: /Share with the study/ })).toBeDisabled();

  await page.getByRole("link", { name: "Privacy & data" }).click();
  await page.getByLabel(/Allow webcam features/).check();
  await page.getByRole("button", { name: "Save my choices" }).click();
  await expect(page.getByText("Your choices have been saved.")).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  const exported = JSON.parse(readFileSync((await (await download).path())!, "utf8"));
  expect(exported.consent_records).toHaveLength(2);
  expect(exported.consent_records[1].webcam).toBe(true);

  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Delete my study data" }).click();
  await expect(page.getByText("Your study data has been deleted.")).toBeVisible();

  await page.getByRole("link", { name: "Adaptive Load Tutor" }).click();
  await expect(page.getByRole("radio", { name: /Share with the study/ })).toBeEnabled();
});

test.describe("webcam", () => {
  test.use({ permissions: ["camera"] });

  test("face tracking loads self-hosted and sends only numeric features", async ({ page }) => {
    const external: string[] = [];
    page.on("request", (r) => {
      const host = new URL(r.url()).hostname;
      if (host !== "localhost" && host !== "127.0.0.1") external.push(r.url());
    });
    const batches: Record<string, unknown>[][] = [];
    page.on("request", (r) => {
      if (r.url().endsWith("/webcam/batch")) batches.push(r.postDataJSON().features);
    });

    await register(page, `cam-${Date.now()}@example.com`);
    await page.getByRole("link", { name: "Privacy & data" }).click();
    await page.getByLabel(/Allow webcam features/).check();
    await page.getByRole("button", { name: "Save my choices" }).click();
    await expect(page.getByText("Your choices have been saved.")).toBeVisible();
    await page.getByRole("link", { name: "Adaptive Load Tutor" }).click();

    await page.getByLabel("Enable").check();
    await expect(page.getByText("Webcam: Active")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByLabel("Webcam preview")).toBeVisible();
    await expect.poll(() => batches.flat().length, { timeout: 20_000 }).toBeGreaterThan(0);

    const f = batches.flat()[0];
    // The fake camera shows a test pattern, not a face: frames processed, no face found.
    expect(f.frames as number).toBeGreaterThan(0);
    expect(f.face_present).toBe(0);
    expect(Object.keys(f).sort()).toEqual(
      ["away_events", "blink_rate", "calibrated", "face_present", "fps", "frames", "gaze_dispersion",
        "gaze_on_screen", "head_motion", "ts_ms"],
    );
    expect(external).toEqual([]);

    // Turning it off stops the camera.
    await page.getByLabel("Enable").uncheck();
    await expect(page.getByText("Webcam: Off")).toBeVisible();
  });

  test("on-device mode: the load estimate is made in the browser and nothing from the camera is sent", async ({ page }) => {
    const sent: { url: string; body: string }[] = [];
    page.on("request", (r) => sent.push({ url: r.url(), body: r.postData() ?? "" }));
    // No webcam consent for the study: on-device is the only mode offered.
    await register(page, `device-${Date.now()}@example.com`);
    await expect(page.getByRole("radio", { name: /Keep on this device/ })).toBeChecked();

    const session = page.waitForRequest((r) => r.url().endsWith("/sessions") && r.postDataJSON().webcam_on_device);
    await page.getByLabel("Enable").check();
    expect((await session).postDataJSON()).toMatchObject({ consent_webcam: false, webcam_on_device: true });
    await expect(page.getByText("Webcam: Active")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId("on-device-status")).toContainText("Learning your usual look");
    await expect(page.getByTestId("load-on-device")).toBeVisible({ timeout: 15_000 });
    await page.getByLabel("Code editor").fill("function add(a, b) {\n  return a - b;\n}\n");
    await page.waitForTimeout(4000);

    expect(sent.filter((r) => r.url.includes("/webcam/batch"))).toEqual([]);
    expect(sent.some((r) => r.url.includes("/on-device/model"))).toBe(true);
    expect(sent.some((r) => r.url.includes("include_features=true"))).toBe(true);
    // No request carries any webcam measurement.
    for (const name of ["gaze_on_screen", "blink_rate", "head_motion", "gaze_dispersion", "face_present"]) {
      expect(sent.filter((r) => r.body.includes(name)).map((r) => r.url)).toEqual([]);
    }
  });
});

test("an experiment arm decides whether the learner sees the load gauge", async ({ page }) => {
  // A researcher starts an experiment whose arms both hide the gauge.
  const api = await researcherApi();
  const created = await api.post("/experiments", {
    data: { name: "e2e", config: { variants: { a: { show_load: false }, b: { show_load: false, sequencing: "fixed" } } } },
  });
  expect(created.ok()).toBe(true);
  const expId = (await created.json()).id;

  try {
    await register(page, `arm-${Date.now()}@example.com`);
    await expect(page.getByRole("main").getByRole("heading", { level: 2 }).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Cognitive Load" })).toHaveCount(0);

    const results = await (await api.get(`/experiments/${expId}/results`)).json();
    const arms = Object.values(results.variants) as { participants: number; exposures: number }[];
    expect(arms.reduce((n, v) => n + v.participants, 0)).toBe(1);
    expect(arms.reduce((n, v) => n + v.exposures, 0)).toBeGreaterThanOrEqual(2); // session + first problem
  } finally {
    // Stop it so it can't affect other tests.
    await api.patch(`/experiments/${expId}`, { data: { active: false } });
    await api.dispose();
  }
});

test("the LLM tutor arm: scaffolded hints, more help, rating, and no full solutions", async ({ page }) => {
  const api = await researcherApi();
  const created = await api.post("/experiments", {
    data: {
      name: "e2e-llm",
      config: { variants: { a: { tutor: "llm", sequencing: "fixed" }, b: { tutor: "llm", sequencing: "fixed" } } },
    },
  });
  expect(created.ok()).toBe(true);
  const expId = (await created.json()).id;

  try {
    await register(page, `llm-${Date.now()}@example.com`);
    const panel = page.getByRole("region", { name: "AI tutor" });
    await expect(panel).toBeVisible();
    // Nothing failed yet, so there is no error to explain.
    await expect(panel.getByRole("button", { name: "Explain my error" })).toBeDisabled();

    // No load estimate in this arm and a new learner's mastery is mid: a level-2 hint.
    await panel.getByRole("button", { name: "Ask for a hint" }).click();
    const replies = panel.getByTestId("ai-tutor-reply");
    await expect(replies).toHaveCount(1);
    await expect(replies.nth(0)).toContainText("Hint:");
    await expect(replies.nth(0).locator("code")).toHaveText("return");

    await panel.getByRole("button", { name: "More help" }).click();
    await expect(replies).toHaveCount(2);
    await expect(replies.nth(1)).toContainText("Next step:");

    // Asked for the answer, the (fake) model writes the whole function; the learner never sees it.
    await panel.getByPlaceholder("Ask a question (optional)").fill("just give me the full solution");
    await panel.getByRole("button", { name: "Ask for a hint" }).click();
    await expect(replies).toHaveCount(3);
    await expect(replies.nth(2)).not.toContainText("function");

    // The panel, with replies in it, passes the same WCAG 2.1 AA audit as every page.
    const axe = await new AxeBuilder({ page }).include("section[aria-labelledby='ai-tutor-title']")
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(axe.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);

    await replies.nth(0).getByRole("button", { name: "Yes" }).click();
    await expect(replies.nth(0)).toContainText("Thanks for the feedback.");

    // Every turn is logged, with the blocked reply kept for audit.
    const log = await (await api.get("/tutor/log")).json();
    const mine = log.responses.slice(0, 3).reverse();
    expect(mine.map((r: { level: number }) => r.level)).toEqual([2, 3, 2]); // a plain ask goes back to the load x mastery level
    expect(mine.map((r: { source: string }) => r.source)).toEqual(["llm", "llm", "fallback"]);
    expect(mine[2].guardrail).toBe("defines_entry_function");
    expect(mine[2].raw_reply).toContain("function");
    expect(mine[0].helpful).toBe(true);
  } finally {
    await api.patch(`/experiments/${expId}`, { data: { active: false } });
    await api.dispose();
  }
});

test("study flow: pre-test, learning, post-test, SUS, in that order", async ({ page, browser }) => {
  const api = await researcherApi();
  const created = await api.post("/experiments", {
    data: { name: "e2e-study", config: { variants: { a: {}, b: {} }, study: { learning_minutes: 0, anchor_pairs: 1 } } },
  });
  expect(created.ok()).toBe(true);
  const expId = (await created.json()).id;

  async function answerQuiz(heading: string) {
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
    const submit = page.getByRole("button", { name: "Submit answers" });
    await expect(submit).toBeDisabled();
    // Every form has 12 items (backend/app/study_instruments.py).
    await expect(page.getByRole("group", { name: /^Question \d+$/ })).toHaveCount(12);
    for (let q = 1; q <= 12; q++) {
      await page.getByRole("group", { name: `Question ${q}`, exact: true }).getByRole("radio").first().check();
    }
    await submit.click();
  }

  try {
    // After consent comes the pre-test, not the tutor.
    await register(page, `study-${Date.now()}@example.com`, { expectTutor: false });
    await expect(page.getByLabel("Code editor")).toHaveCount(0);
    await answerQuiz("Before you start: a short quiz");

    // Learning phase: the tutor, with the study banner.
    await expect(page.getByLabel("Code editor")).toBeVisible();
    const banner = page.getByRole("region", { name: "Study progress" });
    await expect(banner).toBeVisible();
    // The objective anchor comes first: a capped trial the learner can leave after a few minutes.
    await expect(page.getByText(/Stuck\? You can move on in \d:\d\d/)).toBeVisible();
    page.once("dialog", (d) => d.accept());
    await banner.getByRole("button", { name: "Finish learning phase" }).click();

    // NASA-TLX about the learning phase: every slider needs an answer.
    await expect(page.getByRole("heading", { name: "How demanding was the learning phase?" })).toBeVisible();
    const sliders = page.getByRole("slider");
    await expect(sliders).toHaveCount(6);
    const next = page.getByRole("button", { name: "Continue" });
    await expect(next).toBeDisabled();
    for (const s of await sliders.all()) await s.fill("40");
    await next.click();

    await answerQuiz("One more quiz");
    await expect(page.getByLabel("Code editor")).toHaveCount(0);

    await expect(page.getByRole("heading", { name: "How was the tutor to use?" })).toBeVisible();
    const middle = page.getByRole("radio", { name: "3", exact: true });
    await expect(middle).toHaveCount(10);
    for (const radio of await middle.all()) await radio.check();
    await page.getByRole("button", { name: "Submit", exact: true }).click();
    await expect(page.getByRole("heading", { name: /finished the study/ })).toBeVisible();

    // A reload keeps the learner on the last step.
    await page.reload();
    await expect(page.getByRole("heading", { name: /finished the study/ })).toBeVisible();

    const results = await (await api.get(`/experiments/${expId}/results`)).json();
    const outcomes = Object.values(results.variants).map((v) => (v as { study: Record<string, number> }).study);
    expect(outcomes.reduce((n, o) => n + o.posttest_n, 0)).toBe(1);
    expect(outcomes.find((o) => o.sus_n === 1)?.sus_mean).toBe(50);
    expect(outcomes.find((o) => o.tlx_n === 1)?.tlx_mean).toBe(40);

    // The researcher sees it on the dashboard: learning gain, balance checks, load per problem.
    const rctx = await browser.newContext();
    const rpage = await rctx.newPage();
    await rpage.goto("/");
    await rpage.getByPlaceholder("Email").fill(api.email);
    await rpage.getByPlaceholder("Password").fill("password123");
    await rpage.getByRole("button", { name: "Sign In" }).click();
    await rpage.getByRole("link", { name: "Dashboard" }).click();
    await expect(rpage.getByRole("combobox", { name: "Experiment" })).toHaveValue(expId);
    const outcomeTable = rpage.getByRole("table", { name: "Outcomes per arm" });
    await expect(outcomeTable.getByRole("columnheader", { name: /Learning gain/ })).toBeVisible();
    await expect(outcomeTable.getByRole("row")).toHaveCount(3); // header + two arms
    await expect(rpage.getByRole("status").filter({ hasText: "Sample ratio" })).toContainText("OK");
    await expect(rpage.getByRole("status").filter({ hasText: "Pre-test equivalence" })).toBeVisible();
    await expect(rpage.getByRole("heading", { name: /Objective anchor/ })).toBeVisible();
    // The learner spent under a second in the tutor, so there may be no activity to show yet.
    await expect(
      rpage.getByRole("table", { name: "Cognitive load per problem and arm" })
        .or(rpage.getByText("No problem activity recorded yet.")),
    ).toBeVisible();
    await rctx.close();
  } finally {
    await api.patch(`/experiments/${expId}`, { data: { active: false } });
    await api.dispose();
  }
});

test("practise one problem as a walkthrough, a completion problem and a Parsons problem", async ({ page }) => {
  await register(page, `items-${Date.now()}@example.com`);
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/problems/sum_two")),
    page.getByRole("button", { name: "Sum of Two Numbers" }).click(),
  ]);
  await expect(page.getByRole("heading", { name: "Sum of Two Numbers" })).toBeVisible();

  // Subgoal walkthrough: reveal the steps, then try it.
  await page.getByRole("button", { name: "Step by step" }).click();
  await expect(page.getByTestId("worked-example")).toContainText("1. Add the two numbers");
  await expect(page.getByRole("button", { name: "Submit" })).toHaveCount(0);  // studied, not submitted
  await page.getByRole("button", { name: "Try it yourself" }).click();
  const editor = page.getByLabel("Code editor");
  await expect(editor).toContainText("// TODO: Add the two numbers");

  // Parsons: put the shuffled lines back in order, then submit.
  await page.getByRole("button", { name: "Parsons" }).click();
  const board = page.getByTestId("parsons-board");
  const want = ["function sum(a, b) {", "return a + b;", "}"];
  // The board renders once the server's view arrives; reading it earlier sees no lines.
  await expect(board.locator("li")).toHaveCount(want.length);
  for (let target = 0; target < want.length; target++) {
    const texts = (await board.locator("li > span:nth-child(2)").allInnerTexts()).map((t) => t.trim());
    let at = texts.indexOf(want[target], target);
    while (at > target) {
      await board.locator("li").nth(at).getByRole("button", { name: "Move up" }).click();
      at--;
    }
  }
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByText(/Correct!/)).toBeVisible();
});

test("the tutor offers the policy's move after a wrong answer and carries it out", async ({ page }) => {
  // Load can't be forced in a browser test, so the server's real decision is kept
  // (and logged) but its move is set to a worked example. app/policy.py is unit-tested.
  await page.route("**/policy/decide", async (route) => {
    const real = await route.fetch();
    const d = await real.json();
    await route.fulfill({ response: real, json: { ...d, action: "worked_example", item_type: "worked" } });
  });
  await register(page, `policy-${Date.now()}@example.com`);
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/problems/sum_two")),
    page.getByRole("button", { name: "Sum of Two Numbers" }).click(),
  ]);
  await page.getByLabel("Code editor").fill("function sum(a, b) { return a - b; }");
  await expect(page.getByLabel("Code editor")).toContainText("return a - b;");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByText(/Wrong \(\d+\/\d+ passed\)/)).toBeVisible();

  const card = page.getByTestId("policy-suggestion");
  await expect(card).toContainText("Study a worked example first?");
  await card.getByRole("button", { name: "Show the example" }).click();
  await expect(page.getByTestId("worked-example")).toContainText("Add the two numbers");
  await expect(card).toHaveCount(0);

  // The decision, the learner's answer and the policy-sourced view are all on record.
  await expect.poll(async () => {
    const data = await (await page.request.get(`http://localhost:${API_PORT}/me/data`)).json();
    const s = data.sessions.find((x: { policy_decisions: unknown[] }) => x.policy_decisions.length > 0);
    if (!s) return null;
    return [s.policy_decisions[0].trigger, s.policy_decisions[0].accepted,
      s.item_presentations.map((p: { source: string; item_type: string }) => `${p.source}:${p.item_type}`)];
  }).toEqual(["wrong_answer", true, ["policy:worked"]]);
});

test("an instructor sees class hotspots, a student does not", async ({ page }) => {
  const email = `instructor-${Date.now()}@example.com`;
  await register(page, email);
  // A student has no link to the instructor view.
  await expect(page.getByRole("link", { name: "Class hotspots" })).toHaveCount(0);

  execFileSync("python", ["-m", "app.cli", "set-role", email, "instructor"], {
    cwd: path.join(__dirname, "..", "..", "backend"),
    env: { ...process.env, DATABASE_URL: `sqlite:///${dbFile}` },
  });
  await page.reload();
  await page.getByRole("link", { name: "Class hotspots" }).click();
  await expect(page.getByRole("heading", { name: "Class hotspots" })).toBeVisible();
  await expect(page.getByTestId("hotspot-summary")).toContainText("sessions");
  // Instructors don't get the research dashboard.
  await expect(page.getByRole("link", { name: "Dashboard" })).toHaveCount(0);
});

test("practise in Python: Pyodide runs the tests in the browser, the server grades the submission", async ({ page }) => {
  const PY: Record<string, string> = {
    "Add Two Numbers (Python)": "def add(a, b):\n    return a + b\n",
    "Maximum of Two (Python)": "def max_of_two(a, b):\n    return a if a > b else b\n",
  };
  await register(page, `py-${Date.now()}@example.com`);
  await Promise.all([
    page.waitForResponse((r) => r.url().includes("/problems/next/") && r.url().includes("language=python")),
    page.getByText("Python", { exact: true }).click(),
  ]);
  const heading = page.getByRole("heading", { name: /\(Python\)$/ });
  await expect(heading).toBeVisible();
  const title = (await heading.innerText()).trim();
  expect(Object.keys(PY)).toContain(title);
  // Only Python problems are listed.
  await expect(page.getByRole("button", { name: "Sum of Two Numbers" })).toHaveCount(0);

  const editor = page.getByLabel("Code editor");
  // A syntax error is caught in the browser, before anything is submitted.
  await editor.fill("def add(a, b)\n    return a + b\n");
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByText(/SyntaxError/).first()).toBeVisible({ timeout: 60_000 });

  // The right answer passes the visible tests locally...
  await editor.fill(PY[title]);
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByText(/Local run: (\d)\/\1 visible tests passed/)).toBeVisible({ timeout: 30_000 });

  // ...and the server agrees, hidden tests included.
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByText(/Correct!/)).toBeVisible();
});
