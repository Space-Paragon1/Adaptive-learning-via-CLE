import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const SOLUTIONS: Record<string, string> = {
  "Sum of Two Numbers": "function sum(a, b) { return a + b; }",
  "Maximum of Two": "function maxOfTwo(a, b) { return a > b ? a : b; }",
  "Absolute Value": "function absolute(n) { return n < 0 ? -n : n; }",
  "Even or Odd": "function isEven(n) { return n % 2 === 0; }",
  "Celsius to Fahrenheit": "function celsiusToFahrenheit(c) { return c * 9 / 5 + 32; }",
  "Is Prime": "function isPrime(n) { for (let i = 2; i * i <= n; i++) if (n % i === 0) return false; return n >= 2; }",
};

async function register(page: Page, email: string, { telemetry = true } = {}) {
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
  await expect(page.getByLabel("Code editor")).toBeVisible();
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
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  const title = await currentTitle(page);
  const editor = page.getByLabel("Code editor");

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
  await expect(page.getByRole("button", { name: "Next Problem" })).toBeVisible();

  // Rate effort: the label must be accepted by the API.
  const labelResponse = page.waitForResponse((r) => r.url().endsWith("/labels/effort"));
  await page.getByLabel("Effort rating").fill("6");
  await page.getByRole("button", { name: "Rate" }).click();
  expect((await labelResponse).status()).toBe(200);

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
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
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
  // Webcam was not consented to, so the toggle is locked.
  await expect(page.getByLabel("Enable")).toBeDisabled();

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
  await expect(page.getByLabel("Enable")).toBeEnabled();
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
});
