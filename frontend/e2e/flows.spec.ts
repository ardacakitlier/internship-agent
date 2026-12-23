import {
  choose,
  expect,
  expectAccessible,
  expectNothingCutOff,
  PATHS,
  test,
  visit,
} from "./fixtures";

const phone = { width: 390, height: 844 };

test("finds an internship, reads it, and comes back to the same list", async ({ page }) => {
  await visit(page, "/discover");
  await page.getByRole("searchbox").fill("DATA");
  await expect(page).toHaveURL(/q=DATA/);
  await page.getByRole("button", { name: /^Status/ }).click();
  await page.getByRole("menuitemcheckbox", { name: /Offered/ }).click();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/status=offered/);
  await page.getByRole("combobox", { name: /^Sort by/ }).click();
  await page.getByRole("option", { name: "Company" }).click();
  await expect(page).toHaveURL(/sort=company/);
  const list = page.url();

  const row = page.getByRole("link", { name: "Data Platform Intern" });
  await row.click();
  const panel = page.getByRole("dialog", { name: /Data Platform Intern/ });
  await expect(panel.getByRole("heading", { name: "How it fits you" })).toBeVisible();
  await expect(panel.getByRole("link", { name: /Open original listing/ })).toHaveAttribute(
    "href",
    /^https:\/\/example\.com\//,
  );

  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(row).toBeFocused();
  expect(page.url()).toBe(list);
  await page.reload();
  await expect(row).toBeVisible();
  await expect(page.getByRole("searchbox")).toHaveValue("DATA");
});

test("goes back from a listing with the browser's own button", async ({ page }) => {
  await visit(page, "/");
  await page.getByRole("link", { name: "Backend Engineering Intern (Python)" }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page).toHaveURL(/\/$/);
});

test("clears filters and moves between pages", async ({ page }) => {
  await visit(page, "/discover?min_score=90&work=remote");
  await expect(page.getByText("2 internships")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByText("42 internships")).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await expect(page.getByRole("button", { name: "Next" })).toBeDisabled();
});

test("lists as many strong matches as the overview counts", async ({ page, request }) => {
  // The demo has a strong match that is being sent, which is no longer open.
  const sending = await request.get("/api/v1/applications?state=sending");
  const { items } = (await sending.json()) as { items: { title: string; match: object }[] };
  expect(items).toEqual([
    expect.objectContaining({ match: expect.objectContaining({ level: "strong" }) }),
  ]);

  await visit(page, "/");
  const figure = page.getByRole("link", { name: /^Strong matches/ });
  const count = Number(/^Strong matches\s+(\d+)/.exec(await figure.innerText())?.[1]);
  expect(count).toBeGreaterThan(0);
  await figure.click();
  const expectTheSameListings = async () => {
    await expect(page.getByText(`${count} internships`, { exact: true })).toBeVisible();
    await expect(page.getByRole("row", { name: /^\d+/ })).toHaveCount(count);
    await expect(page.getByRole("row", { name: items[0]?.title ?? "" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Open matches/ })).toBeVisible();
  };
  await expectTheSameListings();
  await expect(page.getByRole("combobox", { name: "Match: 80 or more" })).toBeVisible();
  await page.reload();
  await expectTheSameListings();

  await page.getByRole("button", { name: /^Open matches/ }).click();
  await expect(page).toHaveURL(/\/discover\?min_score=80$/);
  await expect(page.getByRole("row", { name: items[0]?.title ?? "" })).toBeVisible();
});

for (const [figure, unit] of [
  ["Internships found", "internships"],
  ["Applications sent", "applications"],
] as const) {
  test(`"${figure}" on the overview is the length of the list behind it`, async ({ page }) => {
    await visit(page, "/");
    const link = page.getByRole("link", { name: new RegExp(`^${figure}`) });
    const count = new RegExp(`^${figure}\\s+(\\d+)`).exec(await link.innerText())?.[1] ?? "none";
    await link.click();
    await expect(page.getByText(`${count} ${unit}`, { exact: true })).toBeVisible();
  });
}

test("filters applications by state", async ({ page }) => {
  await visit(page, "/applications");
  await page.getByRole("button", { name: /^Applied/ }).click();
  await expect(page.getByText("9 applications")).toBeVisible();
  await expect(page.getByRole("row", { name: /Applied/ })).toHaveCount(9);
});

test("remembers theme and language, without a flash of the wrong theme", async ({
  page,
  problems,
}) => {
  await page.emulateMedia({ colorScheme: "light" });
  await visit(page, "/settings");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  const settings = page.getByRole("main");
  await settings.getByRole("radio", { name: "Dark" }).click();
  await settings.getByRole("radio", { name: "Türkçe" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Ayarlar" })).toBeVisible();

  // The program is not loaded this time, so only the small script in the head can set the theme.
  await page.route("**/assets/*.js", (route) => route.abort());
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.unroute("**/assets/*.js");
  problems.length = 0;
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "tr");
  await expect(page.getByRole("heading", { level: 1, name: "Ayarlar" })).toBeVisible();
});

test("works with the keyboard alone", async ({ page }) => {
  await visit(page, "/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();

  await page.keyboard.press("Control+k");
  await page.keyboard.type("backend");
  await expect(page.getByRole("option", { name: /Backend/ }).first()).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: /Backend/ })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
});

test("collapses the sidebar", async ({ page }) => {
  await visit(page, "/");
  const sidebar = page.getByRole("complementary");
  await expect(sidebar).toHaveCSS("width", "240px");
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(sidebar).toHaveCSS("width", "56px");
  const box = await sidebar.getByRole("link", { name: "Discover" }).boundingBox();
  expect(box).toMatchObject({ height: 32, width: 39 });
  await expectAccessible(page);
  await page.reload();
  await expect(sidebar).toHaveCSS("width", "56px");
});

test("has a menu on phones", async ({ page }) => {
  await page.setViewportSize(phone);
  await visit(page, "/");
  await expect(page.getByRole("complementary")).toBeHidden();
  await page.getByRole("button", { name: "Open navigation" }).click();
  const menu = page.getByRole("dialog", { name: "Main navigation" });
  await expect(menu).toBeInViewport({ ratio: 1 });
  await expectAccessible(page);
  await menu.getByRole("link", { name: "Discover" }).click();
  await expect(menu).toBeHidden();
  await expect(page.getByRole("heading", { level: 1, name: "Discover" })).toBeVisible();
  await expect(page.getByRole("table")).toBeHidden();
});

test("gives long titles two lines on phones, and one on larger screens", async ({ page }) => {
  const title = "Software Engineering Internship for Payments, Accounting and Internal Tools";
  await page.route("**/api/v1/overview", async (route) => {
    const response = await route.fetch();
    const overview = (await response.json()) as { top_matches: { title: string }[] };
    if (overview.top_matches[0]) overview.top_matches[0].title = title;
    await route.fulfill({ response, json: overview });
  });
  const link = page.getByRole("link", { name: title });
  const lines = () =>
    link.evaluate((one) => one.clientHeight / parseFloat(getComputedStyle(one).lineHeight));
  await page.setViewportSize({ width: 360, height: 740 });
  await visit(page, "/");
  expect(await lines()).toBe(2);
  await expectNothingCutOff(page);
  await expectAccessible(page);
  await page.setViewportSize({ width: 1280, height: 720 });
  expect(await lines()).toBe(1);

  // The whole row still opens the listing, not only the words.
  await page.setViewportSize({ width: 360, height: 740 });
  const row = page.getByRole("listitem").filter({ has: link });
  const box = await row.boundingBox();
  await row.click({ position: { x: (box?.width ?? 0) - 4, y: (box?.height ?? 0) - 4 } });
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("respects reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await visit(page, "/?job=1");
  const duration = await page
    .getByRole("dialog")
    .evaluate((panel) => parseFloat(getComputedStyle(panel).animationDuration));
  expect(duration).toBeLessThan(0.001);
});

test("shows charts as bars and as a table", async ({ page }) => {
  await visit(page, "/usage");
  const chart = page.getByRole("region", { name: "Requests per day" });
  await chart.locator(".recharts-bar-rectangle").last().hover();
  await expect(chart.getByText(/2026|2027/)).toBeVisible();
  await chart.getByRole("button", { name: /Show as table/ }).click();
  await expect(chart.getByRole("row")).toHaveCount(31);
  await expectAccessible(page);
});

test("marks the demo on every page", async ({ page }) => {
  for (const path of PATHS) {
    await visit(page, path);
    await expect(page.getByRole("button", { name: /^Demo/ })).toBeVisible();
  }
});

test("looking around costs nothing and changes nothing", async ({ page, request }) => {
  const read = async () => {
    const paths = ["usage", "applications?page_size=100", "jobs?page_size=100"];
    const answers = await Promise.all(paths.map((path) => request.get(`/api/v1/${path}`)));
    return Promise.all(answers.map((answer) => answer.text()));
  };
  const before = await read();
  await choose(page, { theme: "dark", language: "en" });
  for (const path of PATHS) {
    await visit(page, path);
    await page.reload();
  }
  expect(await read()).toEqual(before);
});

test("documents the API without the internet", async ({ page }) => {
  await page.goto("/api-docs/index.html");
  await expect(page.getByRole("heading", { name: /InternOS API/ })).toBeVisible();
  await expect(page.getByText("/api/v1/overview", { exact: true })).toBeVisible();
});
