import { expect, test } from "@playwright/test";

test("home page renders skeleton", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Панель проектов" })).toBeVisible();
  await expect(page.getByText("Pipeline")).toBeVisible();
});
