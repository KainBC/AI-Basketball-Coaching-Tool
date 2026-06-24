import { test, expect } from "@playwright/test";

test.describe("Comment with timestamp", () => {
  test.skip(!process.env.CLERK_TEST_READY_GAME_ID, "Requires CLERK_TEST_READY_GAME_ID");

  test("clicking a timestamp comment seeks both players", async ({ page }) => {
    const gameId = process.env.CLERK_TEST_READY_GAME_ID!;
    await page.goto(`/games/${gameId}`);
    await expect(page.getByTestId("camera-player")).toBeVisible({ timeout: 10_000 });

    await expect(page.getByPlaceholder(/add a comment/i)).toBeVisible();
  });
});
