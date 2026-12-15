import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

// Starts the API (SQLite, local grader) and the production frontend build,
// then drives a real browser through them.
const root = path.resolve(__dirname, "..");
export const API_PORT = 8765;
export const WEB_PORT = 3765;
export const dbFile = path.join(__dirname, ".e2e.db");

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  // One test at a time: several tests start an experiment or a study, and the newest active
  // one applies to every learner, so a test running alongside would land in it.
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    ...devices["Desktop Chrome"],
    launchOptions: {
      // A synthetic camera (a test pattern, no face) for the webcam test; unused elsewhere.
      args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
      ...(process.env.PW_CHROMIUM_PATH ? { executablePath: process.env.PW_CHROMIUM_PATH } : {}),
    },
  },
  webServer: [
    {
      command:
        `rm -f ${dbFile} && alembic upgrade head && ` +
        `uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: path.join(root, "backend"),
      url: `http://127.0.0.1:${API_PORT}/health`,
      env: {
        DATABASE_URL: `sqlite:///${dbFile}`,
        ALLOWED_ORIGINS: `http://localhost:${WEB_PORT}`,
        GRADER_BACKEND: "local",
        LOG_FORMAT: "text",
        BCRYPT_ROUNDS: "4",
        // The LLM tutor runs against a deterministic offline stand-in: no API key, no network.
        LLM_TUTOR_ENABLED: "true",
        LLM_TUTOR_BACKEND: "fake",
      },
      reuseExistingServer: false,
      timeout: 60_000,
  // One test at a time: several tests start an experiment or a study, and the newest active
  // one applies to every learner, so a test running alongside would land in it.
  workers: 1,
    },
    {
      command: `npm run build && npx next start -p ${WEB_PORT}`,
      cwd: path.join(root, "frontend"),
      url: `http://localhost:${WEB_PORT}`,
      env: { NEXT_PUBLIC_API_BASE: `http://localhost:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});
