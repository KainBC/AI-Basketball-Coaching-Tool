import { test, expect } from "@playwright/test";

// These tests require CLERK_TEST_USER_EMAIL and CLERK_TEST_USER_PASSWORD env vars
// and a running FastAPI backend at NEXT_PUBLIC_API_URL.
test.describe("Upload flow", () => {
  test.skip(!process.env.CLERK_TEST_USER_EMAIL, "Requires CLERK_TEST_USER_EMAIL");

  test("coach can upload a game and see it on dashboard", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /sign in/i }).click();
    await page.getByLabel(/email/i).fill(process.env.CLERK_TEST_USER_EMAIL!);
    await page.getByRole("button", { name: /continue/i }).click();
    await page.getByLabel(/password/i).fill(process.env.CLERK_TEST_USER_PASSWORD!);
    await page.getByRole("button", { name: /continue/i }).click();
    await page.waitForURL("/dashboard");

    await page.getByRole("link", { name: /upload/i }).click();
    await page.getByLabel(/game title/i).fill("E2E Test Game");

    const input = page.locator('input[type="file"]');
    await input.setInputFiles({
      name: "test.mp4",
      mimeType: "video/mp4",
      buffer: Buffer.alloc(1024, 0),
    });

    await page.getByRole("button", { name: /upload/i }).click();

    await page.waitForURL(/\/games\/[a-f0-9-]+$/);
    await expect(page.getByText(/processing|uploading/i)).toBeVisible({ timeout: 10_000 });
  });
});
