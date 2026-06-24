import { test, expect } from "@playwright/test";

test.describe("Clip creation", () => {
  test.skip(!process.env.CLERK_TEST_READY_GAME_ID, "Requires CLERK_TEST_READY_GAME_ID");

  test("coach can create a clip from the player screen", async ({ page }) => {
    const gameId = process.env.CLERK_TEST_READY_GAME_ID!;

    await page.goto(`/games/${gameId}`);
    await expect(page.getByTestId("camera-player")).toBeVisible({ timeout: 10_000 });

    await page.getByText(/start clip/i).click();
    await page.getByPlaceholder(/clip title/i).fill("E2E Clip");
    await page.getByRole("button", { name: /save clip/i }).click();

    await page.goto(`/games/${gameId}/clips`);
    await expect(page.getByText("E2E Clip")).toBeVisible({ timeout: 5_000 });
  });
});
