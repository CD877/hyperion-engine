import { defineConfig } from "@playwright/test";

if (process.env.HYPERION_TEST_SENTINEL !== "disposable" || !process.env.HYPERION_E2E_TOKEN) {
  throw new Error("Run via scripts/e2e.sh against the guarded disposable project");
}

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  timeout: 60000,
  expect: { timeout: 10000 },
  reporter: [["line"], ["./tests/e2e/sanitized-reporter.ts"]],
  outputDir: process.env.HYPERION_E2E_RESULTS_DIR,
  use: {
    browserName: "chromium",
    baseURL: "http://127.0.0.1:13000",
    trace: "off",
    video: "off",
    screenshot: "off",
    serviceWorkers: "block",
  },
});
