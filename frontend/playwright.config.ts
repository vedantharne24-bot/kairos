import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against the real stack: a freshly seeded backend on :8001 (its own SQLite file,
 * so dev data is untouched) and the Vite app on :5174 proxying to it.
 *
 *   npm run test:e2e          # uses the installed Microsoft Edge locally
 *   CI: npx playwright install --with-deps chromium && E2E_BROWSER=chromium npm run test:e2e
 */
const isWindows = process.platform === "win32";
const python = process.env.E2E_PYTHON ?? (isWindows ? "..\\.venv\\Scripts\\python.exe" : "../.venv/bin/python");
const backendEnv = {
  DATABASE_URL: "sqlite:///./e2e.db",
  ENVIRONMENT: "development",
  JWT_SECRET: "e2e-only-secret-not-for-production-0123456789",
  SEED_DEMO_PASSWORD: "Kairos@2026",
  FACULTY_INVITE_CODE: "E2E-INVITE",
  CORS_ORIGINS: "http://localhost:5174",
  LOG_LEVEL: "WARNING",
  // These journeys exercise stand-alone mode (manual entry). The college ERP link + automatic sync is
  // covered end-to-end by backend/tests/test_college_integration.py against the real college app.
  COLLEGE_API_URL: "",
  COLLEGE_API_KEY: "",
};

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:5174",
    trace: "retain-on-failure",
    ...(process.env.E2E_BROWSER === "chromium" ? devices["Desktop Chrome"] : { ...devices["Desktop Edge"], channel: "msedge" }),
  },
  webServer: [
    {
      command: `${python} -m app.cli seed --reset && ${python} -m uvicorn app.main:app --port 8001`,
      cwd: "../backend",
      env: backendEnv,
      url: "http://127.0.0.1:8001/ready", // waits for the model warm-up, not just process start
      timeout: 240_000,
      reuseExistingServer: false,
    },
    {
      command: "npx vite --port 5174 --strictPort",
      env: { VITE_API_PROXY: "http://127.0.0.1:8001" },
      url: "http://localhost:5174",
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
});
