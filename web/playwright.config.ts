import { defineConfig, devices } from "@playwright/test";

// End-to-end: the real API (with a fresh case database) serving the production build of the app.
const PORT = 8001;
const DB = "/tmp/ledgerwatch-e2e.db";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false, // tests share one case database and run in order
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: "retain-on-failure",
    launchOptions: process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {},
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1400, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"] }, testMatch: /mobile\.spec\.ts/ },
  ],
  webServer: {
    cwd: "..",
    command:
      `sh -c 'rm -f ${DB}* && DATABASE_URL=sqlite:///${DB} alembic -c app/alembic.ini upgrade head && ` +
      `DATABASE_URL=sqlite:///${DB} LEDGERWATCH_STATIC_DIR=web/dist SECRET_KEY=e2e-secret-key-long-enough-for-hs256-0123456789 ` +
      `uvicorn app.main:app --port ${PORT}'`,
    url: `http://127.0.0.1:${PORT}/api/ready`,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
