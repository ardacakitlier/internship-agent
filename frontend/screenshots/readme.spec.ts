import type { Page } from "@playwright/test";
import { choose, type Look, test, visit } from "../e2e/fixtures";

const desktop = { width: 1440, height: 900 };

async function take(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: `../docs/screenshots/${name}.png` });
}

const PICTURES: [name: string, path: string, theme: Look["theme"]][] = [
  ["overview-dark", "/", "dark"],
  ["overview-light", "/", "light"],
  ["discover", "/discover", "dark"],
  ["internship", "/discover?job=32", "dark"],
  ["applications", "/applications?group=submitted", "dark"],
  ["calendar", "/calendar", "dark"],
  ["commute", "/commute", "dark"],
  ["skills", "/skills", "dark"],
  ["cv", "/cv?for=37", "dark"],
  ["analytics", "/analytics", "dark"],
  ["ai-usage", "/usage", "dark"],
];

for (const [name, path, theme] of PICTURES) {
  test(name, async ({ page }) => {
    await page.setViewportSize(desktop);
    await choose(page, { theme, language: "en" });
    await visit(page, path);
    await take(page, name);
  });
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  test("mobile", async ({ page }) => {
    await choose(page, { theme: "dark", language: "en" });
    await visit(page, "/");
    await take(page, "mobile");
  });
});
