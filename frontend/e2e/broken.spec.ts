import { expect, test } from "@playwright/test";

test("says what to do when the program was stopped", async ({ page }) => {
  await page.route("**/api/v1/**", (route) => route.abort());
  await page.goto("/discover");
  await expect(page.getByRole("alert")).toContainText("does not answer");
  await page.unroute("**/api/v1/**");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("link", { name: "Data Engineering Intern" })).toBeVisible();
});

test("shows placeholders while the data is on its way", async ({ page }) => {
  let answer = () => {};
  const wait = new Promise<void>((resolve) => (answer = resolve));
  await page.route("**/api/v1/overview", async (route) => {
    await wait;
    await route.continue();
  });
  await page.goto("/");
  await expect(page.getByRole("main").getByRole("status")).toContainText("Loading");
  answer();
  await expect(page.getByRole("heading", { name: /Mira/ })).toBeVisible();
});
