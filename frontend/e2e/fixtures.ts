import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";

export const PATHS = [
  "/",
  "/discover",
  "/applications",
  "/calendar",
  "/commute",
  "/skills",
  "/cv",
  "/analytics",
  "/usage",
  "/profile",
  "/settings",
];

export interface Look {
  theme: "dark" | "light";
  language: "en" | "tr";
}

/** Sets the choices as if they had been made on an earlier visit. */
export async function choose(page: Page, { theme, language }: Look): Promise<void> {
  await page.addInitScript(
    ([theme, language]) => {
      localStorage.setItem("internos.theme", theme);
      localStorage.setItem("internos.language", language);
    },
    [theme, language] as const,
  );
}

/** The demo has at least one application in every state that can last. */
export async function jobIn(page: Page, state: string): Promise<number> {
  const answer = await page.request.get(`/api/v1/applications?state=${state}`);
  const { items } = (await answer.json()) as { items: { job_id: number }[] };
  expect(items.length).toBeGreaterThan(0);
  return items[0]?.job_id ?? 0;
}

/** Opens an address and waits until no placeholder is left and nothing moves any more. */
export async function visit(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await expect(page.locator("h1")).toBeVisible();
  await expect(page.getByRole("status")).toHaveCount(0);
  // An animation that is cancelled, because its element is gone, is over too. A spinner never is.
  await page.evaluate(async () => {
    const animations = document
      .getAnimations()
      .filter((one) => one.effect?.getTiming().iterations !== Infinity);
    await Promise.allSettled(animations.map((one) => one.finished));
  });
}

/** Every test fails on a browser error, a broken file, or a request to another computer. */
export const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page, baseURL }, use) => {
      const problems: string[] = [];
      page.on("console", (message) => {
        if (["error", "warning"].includes(message.type())) problems.push(message.text());
      });
      page.on("pageerror", (error) => problems.push(error.message));
      page.on("request", (request) => {
        const url = request.url();
        if (!url.startsWith(`${baseURL ?? ""}/`) && !url.startsWith("data:")) problems.push(url);
        if (request.method() !== "GET") problems.push(`${request.method()} ${url}`);
      });
      page.on("response", (response) => {
        if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`);
      });
      await use(problems);
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
});

export async function expectAccessible(page: Page): Promise<void> {
  const { violations } = await new AxeBuilder({ page })
    .options({ rules: { "target-size": { enabled: true } } })
    .analyze();
  const found = violations.map(({ id, nodes }) => `${id}: ${nodes.map((n) => n.target).join(" ")}`);
  expect(found).toEqual([]);
}

/** The page may scroll down, never sideways, and no text may stick out of its box. */
export async function expectNothingCutOff(page: Page): Promise<void> {
  const problems = await page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const found: string[] = [];
    if (document.documentElement.scrollWidth > width) found.push("the page scrolls sideways");
    for (const element of document.querySelectorAll<HTMLElement>("button, a, th, dd, h1, h2, h3")) {
      if (!element.checkVisibility() || element.closest(".sr-only")) continue;
      const box = element.getBoundingClientRect();
      const name = `${element.tagName} "${element.innerText.slice(0, 40)}"`;
      if (box.width > 0 && box.right > width + 1) found.push(`${name} leaves the screen`);
      const isShortened = getComputedStyle(element).textOverflow === "ellipsis";
      if (
        !isShortened &&
        element.scrollWidth > element.clientWidth + 2 &&
        element.clientWidth > 0
      ) {
        found.push(`${name} is wider than its box`);
      }
    }
    return found;
  });
  expect(problems).toEqual([]);
}

export { expect };
