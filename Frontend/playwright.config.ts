import { defineConfig, devices } from "@playwright/test";

// Only spin up the Next.js dev server when E2E credentials are present.
// Without Clerk keys the dev server crashes on boot, which would block
// Playwright before the per-test `test.skip()` guards can fire.
const e2eEnabled = Boolean(process.env.CLERK_TEST_USER_EMAIL || process.env.CLERK_TEST_READY_GAME_ID);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 1,
  use: {
    baseURL: "http://localhost:3000",
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  ...(e2eEnabled
    ? {
        webServer: {
          command: "npm run dev",
          url: "http://localhost:3000",
          reuseExistingServer: !process.env.CI,
        },
      }
    : {}),
});
