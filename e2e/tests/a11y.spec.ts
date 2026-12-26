// WCAG 2.1 AA audit of every page with axe-core, plus keyboard and reduced-motion checks.
import { execFileSync } from "node:child_process";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { dbFile } from "../playwright.config";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

async function audit(page: Page, name: string) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  const report = violations.map((v) => ({
    id: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.slice(0, 5).map((n) => `${n.target.join(" ")}: ${n.failureSummary ?? ""}`),
  }));
  expect.soft(report, `${name}: ${JSON.stringify(report, null, 2)}`).toEqual([]);
}

function setRole(email: string, role: string) {
  execFileSync("python", ["-m", "app.cli", "set-role", email, role], {
    cwd: path.join(__dirname, "..", "..", "backend"),
    env: { ...process.env, DATABASE_URL: `sqlite:///${dbFile}` },
  });
}

async function registerToConsent(page: Page, email: string) {
  await page.goto("/");
  await page.getByRole("button", { name: "Register" }).click();
  await page.getByPlaceholder("Display Name").fill("A11y");
  await page.getByPlaceholder("Email").fill(email);
  await page.getByPlaceholder("Password").fill("password123");
  await page.getByRole("button", { name: "Create Account" }).click();
  await expect(page.getByRole("button", { name: "I agree" })).toBeVisible();
}

async function consent(page: Page) {
  await page.getByLabel("I am 18 or older.").check();
  await page.getByLabel("I agree to take part in this study.").check();
  await page.getByLabel("Collect interaction telemetry.").check();
  await page.getByRole("button", { name: "I agree" }).click();
  await expect(page.getByLabel("Code editor")).toBeVisible();
}

test("every page passes axe WCAG 2.1 AA", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Register" })).toBeVisible();
  await audit(page, "login");

  const email = `a11y-${Date.now()}@example.com`;
  await registerToConsent(page, email);
  await audit(page, "consent");
  await consent(page);
  // Some activity, so the dashboard's load heatmap has cells to audit.
  const editor = page.getByLabel("Code editor");
  await editor.click();
  await page.keyboard.type("// working");
  await page.getByRole("button", { name: "Run tests" }).click();
  await expect(page.getByText(/Local run:/)).toBeVisible();
  await page.waitForTimeout(2_500); // the next telemetry batch
  await audit(page, "tutor");

  await page.goto("/privacy");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await audit(page, "privacy");

  setRole(email, "researcher");
  await page.goto("/instructor");
  await expect(page.getByTestId("hotspot-summary")).toBeVisible();
  await audit(page, "instructor");

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expect(page.locator("td", { hasText: "n=" }).first()).toBeVisible();
  await audit(page, "dashboard");
});

test("the editor is fully usable from the keyboard", async ({ page }) => {
  await registerToConsent(page, `kbd-${Date.now()}@example.com`);
  await consent(page);
  const editor = page.getByLabel("Code editor");

  // From a fresh page load, the first Tab stop is the skip link, and it lands on the main content.
  await page.reload();
  await expect(editor).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to main content" });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main#main")).toBeFocused();

  // Tab indents inside the editor rather than leaving it...
  await editor.click();
  await page.keyboard.press("Control+End");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await page.keyboard.type("x");
  await expect(editor).toBeFocused();
  await expect(editor).toContainText(/\n?\s+x/);
  // ...and the way out is described to screen readers.
  await expect(editor).toHaveAttribute("aria-describedby", "code-editor-keyboard-hint");
  await expect(page.locator("#code-editor-keyboard-hint")).toContainText("Esc");

  // Esc then Tab leaves the editor.
  await page.keyboard.press("Escape");
  await page.keyboard.press("Tab");
  await expect(editor).not.toBeFocused();

  // Ctrl+M makes Tab move focus until toggled back.
  await editor.click();
  await page.keyboard.press("Control+m");
  await page.keyboard.press("Tab");
  await expect(editor).not.toBeFocused();
});

test("reduced motion turns off animation and transitions", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const button = page.getByRole("button", { name: "Register" });
  await expect(button).toBeVisible();
  const duration = await button.evaluate((el) => getComputedStyle(el).transitionDuration);
  expect(parseFloat(duration)).toBeLessThan(0.001);

  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.reload();
  const normal = await page.getByRole("button", { name: "Register" })
    .evaluate((el) => getComputedStyle(el).transitionDuration);
  expect(parseFloat(normal)).toBeGreaterThan(0);
});

/** Elements wider than the viewport, which force horizontal scrolling (WCAG 1.4.10). */
async function overflowing(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const out: string[] = [];
    if (document.documentElement.scrollWidth > vw + 1) out.push(`page scrollWidth ${document.documentElement.scrollWidth} > ${vw}`);
    for (const el of Array.from(document.querySelectorAll<HTMLElement>("body *"))) {
      // Code may scroll inside its own box (two-dimensional content); the page may not.
      if (el.closest(".cm-editor, pre, [data-scroll-x]")) continue;
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.right > vw + 1 && getComputedStyle(el).position !== "fixed") {
        out.push(`${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""}.${String(el.className).split(" ").slice(0, 3).join(".")} right=${Math.round(r.right)}`);
      }
    }
    return out.slice(0, 15);
  });
}

test("pages reflow at 320 CSS pixels (400% zoom) without horizontal scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Register" })).toBeVisible();
  expect(await overflowing(page), "login").toEqual([]);
  await registerToConsent(page, `reflow-${Date.now()}@example.com`);
  expect(await overflowing(page), "consent").toEqual([]);
  await consent(page);
  expect(await overflowing(page), "tutor").toEqual([]);
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(await overflowing(page), "privacy").toEqual([]);
});

test("a Parsons problem can be solved with the keyboard alone, and each move is announced", async ({ page }) => {
  await registerToConsent(page, `parsons-kbd-${Date.now()}@example.com`);
  await consent(page);
  await page.getByRole("button", { name: "Sum of Two Numbers" }).click();
  await expect(page.getByRole("heading", { name: "Sum of Two Numbers" })).toBeVisible();
  await page.getByRole("button", { name: "Parsons" }).click();
  const board = page.getByTestId("parsons-board");
  const want = ["function sum(a, b) {", "return a + b;", "}"];
  await expect(board.locator("li")).toHaveCount(want.length);
  const announcement = page.getByTestId("parsons-announcement");
  await expect(announcement).toHaveAttribute("aria-live", "polite");

  let moves = 0;
  for (let target = 0; target < want.length; target++) {
    const texts = (await board.locator("li > span:nth-child(2)").allInnerTexts()).map((t) => t.trim());
    let at = texts.indexOf(want[target], target);
    if (at === target) continue;
    await board.locator("li").nth(at).focus();
    while (at > target) {
      await page.keyboard.press("Alt+ArrowUp");
      at--;
      moves++;
      // Focus stays on the moved line, and its new place is said out loud.
      await expect(board.locator("li").nth(at)).toBeFocused();
      await expect(announcement).toHaveText(`Moved "${want[target]}" to line ${at + 1} of ${want.length}.`);
      await expect(board.locator("li").nth(at)).toHaveAttribute("aria-label", `Line ${at + 1}: ${want[target]}`);
    }
  }
  test.skip(moves === 0, "the server served the lines already in order");
  const submit = page.getByRole("button", { name: "Submit" });
  await submit.focus();
  await page.keyboard.press("Enter");
  // The result is in a live region, so a screen reader announces it.
  await expect(page.getByTestId("submit-result")).toHaveAttribute("role", "status");
  await expect(page.getByTestId("submit-result")).toContainText(/Correct!/);
});

test("a Parsons problem can be solved by dragging lines with the mouse", async ({ page }) => {
  await registerToConsent(page, `parsons-drag-${Date.now()}@example.com`);
  await consent(page);
  await page.getByRole("button", { name: "Sum of Two Numbers" }).click();
  await expect(page.getByRole("heading", { name: "Sum of Two Numbers" })).toBeVisible();
  await page.getByRole("button", { name: "Parsons" }).click();
  const board = page.getByTestId("parsons-board");
  const want = ["function sum(a, b) {", "return a + b;", "}"];
  await expect(board.locator("li")).toHaveCount(want.length);
  const lines = async () => (await board.locator("li > span:nth-child(2)").allInnerTexts()).map((t) => t.trim());

  let drags = 0;
  for (let target = 0; target < want.length; target++) {
    const at = (await lines()).indexOf(want[target], target);
    if (at === target) continue;
    await board.locator("li").nth(at).dragTo(board.locator("li").nth(target));
    drags++;
    await expect.poll(async () => (await lines())[target]).toBe(want[target]);
  }
  test.skip(drags === 0, "the server served the lines already in order");
  expect(await lines()).toEqual(want);
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByTestId("submit-result")).toContainText(/Correct!/);
});

test("the effort prompt's timeout stops once the learner starts using it (WCAG 2.2.1)", async ({ page }) => {
  await page.clock.install();
  await registerToConsent(page, `probe-${Date.now()}@example.com`);
  await consent(page);
  const rate = page.getByRole("button", { name: "Rate my effort" });
  const probe = page.getByRole("region", { name: "Effort check" });

  // Left alone, it closes itself after a minute (counted as a skip).
  await rate.click();
  await expect(probe).toBeVisible();
  await expect(probe).toContainText("Closes in a minute");
  await page.clock.fastForward(61_000);
  await expect(probe).toHaveCount(0);

  // Once focus is inside it, it stays until answered.
  await rate.click();
  await expect(probe).toBeVisible();
  await probe.getByRole("button", { name: /^5:/ }).focus();
  await expect(probe).not.toContainText("Closes in a minute");
  await page.clock.fastForward(5 * 60_000);
  await expect(probe).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(probe).toHaveCount(0);
});

test("the sign-in form has real labels, input purposes and an announced error", async ({ page }) => {
  await page.goto("/");
  const dialog = page.getByRole("dialog", { name: "Adaptive Load Tutor" });
  await expect(dialog).toBeVisible();
  await expect(page.getByRole("button", { name: "Login" })).toHaveAttribute("aria-pressed", "true");
  // Labels stay visible while typing, unlike placeholders (WCAG 3.3.2), and name the fields.
  await expect(page.getByLabel("Email")).toHaveAttribute("autocomplete", "email");
  await expect(page.getByLabel("Password")).toHaveAttribute("autocomplete", "current-password");
  await page.getByRole("button", { name: "Register" }).click();
  await expect(page.getByRole("button", { name: "Register" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Display name")).toHaveAttribute("autocomplete", "nickname");
  await expect(page.getByLabel("Password")).toHaveAttribute("autocomplete", "new-password");

  await page.getByRole("button", { name: "Login" }).click();
  await page.getByLabel("Email").fill(`nobody-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(dialog.getByRole("alert")).toBeVisible();
});

test("screen-reader focus: each screen starts at its heading, and focus is never dropped", async ({ page }) => {
  // Sign-in: focus starts in the form, and a failed sign-in leaves it on the button.
  await page.goto("/");
  await expect(page.getByLabel("Email")).toBeFocused();
  await page.getByLabel("Email").fill(`nobody-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Sign In" }).press("Enter");
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign In" })).toBeFocused();

  // A new screen moves focus to its heading, then the tutor's work area.
  await registerToConsent(page, `focus-${Date.now()}@example.com`);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await consent(page);
  await expect(page.getByRole("main")).toBeFocused();
  await expect(page.getByRole("main").getByRole("heading", { level: 2 }).first()).toBeVisible();

  // Busy buttons keep focus while the code runs, and results land in live regions.
  const run = page.getByRole("button", { name: "Run tests" });
  await run.press("Enter");
  await expect(page.getByText(/Local run: \d+\/\d+ visible tests passed/)).toBeVisible();
  await expect(run).toBeFocused();
  const submit = page.getByRole("button", { name: "Submit", exact: true });
  await submit.press("Enter");
  await expect(page.getByTestId("submit-result")).toContainText(/Wrong|Correct/);
  await expect(submit).toBeFocused();

  // The effort check is announced through a status that is always on the page,
  // and answering it puts focus back on "Rate my effort".
  const rate = page.getByRole("button", { name: "Rate my effort" });
  await rate.click();
  await expect(page.getByRole("status").filter({ hasText: "Effort check:" })).toHaveText(/Rate it from 1 to 9/);
  await page.getByRole("region", { name: "Effort check" }).getByRole("button", { name: /^4:/ }).press("Enter");
  await expect(rate).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Effort rating saved." })).toBeAttached();
});
