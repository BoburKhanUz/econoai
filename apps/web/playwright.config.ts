// Browser e2e tests against the REAL running stack (docker compose): no request mocking. See e2e/README.md.
import { defineConfig, devices } from "@playwright/test";

import { STORAGE_STATE } from "./e2e/env";

const executablePath = process.env.E2E_CHROMIUM_EXECUTABLE || undefined;

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  // One temporary user and one local model: tests run one after another, in file order.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : [["list"]],
  globalSetup: "./e2e/global-setup.ts",
  globalTeardown: "./e2e/global-teardown.ts",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    storageState: STORAGE_STATE,
    // Off by default; CI passes --trace retain-on-failure.
    trace: "off",
    screenshot: "only-on-failure",
    launchOptions: executablePath ? { executablePath } : {},
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
