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
