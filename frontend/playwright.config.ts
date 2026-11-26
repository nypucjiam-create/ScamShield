import { defineConfig, devices } from "@playwright/test";

// Expects the backend on :8000 (with Postgres + migrations + `cli seed --no-demo`) and the frontend on :3000.
// Locally both are usually already running (reuseExistingServer). In CI the webServer commands start them.
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const channel = process.env.PW_CHANNEL; // e.g. "msedge" to use an installed browser instead of a downloaded one

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    locale: "en-US",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], ...(channel ? { channel } : {}) } }],
  webServer: process.env.E2E_NO_SERVER
    ? undefined
    : [
        {
          command: "uv run uvicorn app.main:app --host 127.0.0.1 --port 8000",
          cwd: "../backend",
          url: "http://127.0.0.1:8000/api/v1/health/ready",
          reuseExistingServer: !process.env.CI,
          timeout: 120_000,
        },
        {
          command: process.env.CI ? "npm run start" : "npm run dev",
          url: BASE_URL,
          reuseExistingServer: !process.env.CI,
          timeout: 180_000,
        },
      ],
});
