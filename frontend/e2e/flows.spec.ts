import type { Analytics, SearchView } from "../src/api/client";
import {
  choose,
  expect,
  expectAccessible,
  expectNothingCutOff,
  jobIn,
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
  await page.getByRole("menuitemcheckbox", { name: /Suggested/ }).click();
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
  await expect(page.getByText("45 internships")).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await expect(page.getByRole("button", { name: "Next" })).toBeDisabled();
});

test("lists as many strong matches as the overview counts", async ({ page, request }) => {
  // The demo has a strong match whose email may have left, so it is no longer open.
  const unconfirmed = await request.get("/api/v1/applications?state=unconfirmed");
  const { items } = (await unconfirmed.json()) as { items: { title: string; match: object }[] };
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
    await expect(page.getByRole("button", { name: /^Open to apply/ })).toBeVisible();
  };
  await expectTheSameListings();
  await expect(page.getByRole("combobox", { name: "Match: 80 or more" })).toBeVisible();
  await page.reload();
  await expectTheSameListings();

  await page.getByRole("button", { name: /^Open to apply/ }).click();
  await expect(page).toHaveURL(/\/discover\?min_score=80$/);
  await expect(page.getByRole("row", { name: items[0]?.title ?? "" })).toBeVisible();
});

for (const [figure, unit] of [
  ["Internships found", "internships"],
  ["Submitted applications", "submitted applications"],
] as const) {
  test(`"${figure}" on the overview is the length of the list behind it`, async ({ page }) => {
    await visit(page, "/");
    const link = page.getByRole("link", { name: new RegExp(`^${figure}`) });
    const count = new RegExp(`^${figure}\\s+(\\d+)`).exec(await link.innerText())?.[1] ?? "none";
    await link.click();
    await expect(page.getByText(`${count} ${unit}`, { exact: true })).toBeVisible();
  });
}

test("counts what waits for the student, and opens exactly those lists", async ({ page }) => {
  await visit(page, "/");
  const panel = page.getByRole("region", { name: "Needs your attention" });
  const parts = await panel.getByRole("link").allInnerTexts();
  expect(parts).toHaveLength(6);
  for (const part of parts) {
    const count = /^\d+/.exec(part)?.[0] ?? "none";
    await panel.getByRole("link", { name: part.split("\n")[0] ?? "" }).click();
    if (part.includes("without a time")) {
      await expect(page.getByText("The time is missing")).toHaveCount(Number(count));
      await page.goBack();
      continue;
    }
    const unit = count === "1" ? "opportunity" : "opportunities";
    await expect(page.getByText(`${count} tracked ${unit}`, { exact: true })).toBeVisible();
    await page.goBack();
  }
});

test("explains an email that may have left, without a way to send it again", async ({ page }) => {
  await visit(page, `/applications?job=${await jobIn(page, "unconfirmed")}`);
  const panel = page.getByRole("dialog");
  await expect(panel.getByText("Delivery unconfirmed").first()).toBeVisible();
  await expect(panel.getByText(/^Not safe yet/)).toBeVisible();
  await expect(panel.getByRole("button")).toHaveText([""]); // only the cross that closes it
  const steps = await panel.getByRole("listitem").allInnerTexts();
  const order = ["Found", "Suggested to you", "Letter prepared", "Sending started"];
  expect(
    steps.filter((step) => /\n.*2\d{3}/.test(step)).map((step) => step.split("\n")[0]),
  ).toEqual([...order, "Delivery not confirmed"]);
});

test("says what an answer seems to mean, and leaves the decision to the student", async ({
  page,
}) => {
  await visit(page, "/");
  await page.getByRole("link", { name: /^1 answer to read/ }).click();
  const row = page.getByRole("row", { name: /Answer to read/ });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText("Applied");
  await row.getByRole("link").click();
  const panel = page.getByRole("dialog");
  await expect(panel.getByText(/It seems to be an invitation to an interview/)).toBeVisible();
  await expect(panel.getByText(/choose in Telegram what it means/)).toBeVisible();
  await expect(panel.getByRole("button")).toHaveText([""]);
});

test("shows the way of an application to a job offer", async ({ page }) => {
  await visit(page, `/applications?job=${await jobIn(page, "job_offer")}`);
  const steps = await page.getByRole("dialog").getByRole("listitem").allInnerTexts();
  expect(steps.map((step) => step.split("\n")[0]).slice(-5)).toEqual([
    "Application sent",
    "An answer arrived",
    "You recorded an interview",
    "An answer arrived",
    "You recorded a job offer",
  ]);
});

test("shows an interview from the overview to the calendar and the listing", async ({ page }) => {
  await visit(page, "/");
  const next = page.getByRole("link", { name: /^Next interview/ });
  const when = /interview: (.+, \d\d:\d\d),/.exec(await next.innerText())?.[1] ?? "none";
  await next.click();
  const interviews = page.getByRole("region", { name: "Interviews" });
  await expect(interviews.getByText(when)).toBeVisible();
  await expect(interviews.getByText(/^At the same time: .+\(\d/)).toBeVisible();

  const week = page.getByRole("region", { name: "Your week" });
  await week.getByRole("link", { name: "Internal Tools Intern" }).click();
  await expect(page.getByRole("dialog").getByText(when)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    interviews.getByRole("link", { name: "Download (.ics)" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("interviews.ics");
});

test("moves between weeks, and back with the browser's own button", async ({ page }) => {
  await visit(page, "/calendar");
  const title = page.getByRole("main").getByRole("heading", { level: 2 }).first();
  const thisWeek = await title.innerText();
  await page.getByRole("link", { name: "Next week" }).click();
  await expect(title).not.toHaveText(thisWeek);
  await expect(page.getByText(/h free in this week$/)).toBeVisible();
  await page.goBack();
  await expect(title).toHaveText(thisWeek);
  await page.getByRole("link", { name: "Previous week" }).click();
  await expect(title).not.toHaveText(thisWeek);
  await page.getByRole("link", { name: "This week" }).click();
  await expect(title).toHaveText(thisWeek);
});

test("leads from the comparison and the map to the listings", async ({ page }) => {
  await visit(page, "/commute");
  const trips = page.getByRole("region", { name: "Trips to open listings" });
  const backend = trips.getByRole("listitem").filter({ hasText: "Backend Engineering Intern" });
  await expect(backend).toContainText("Hybrid, 2 days a week in the office");
  await expect(backend).toContainText("min from university");
  await expect(trips.getByText(/points? less/).first()).toBeVisible();
  await backend.getByRole("link").click();
  await expect(page.getByRole("dialog").getByText("From university")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();

  const link = page.getByRole("link", { name: /^\d+ internships$/ }).first();
  const count = await link.innerText();
  await link.click();
  await expect(page.getByRole("main").getByText(count)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Open to apply/ })).toBeVisible();
});

test("leads from a missing skill to the listings that ask for it", async ({ page }) => {
  await visit(page, "/skills");
  const learn = page.getByRole("region", { name: "Worth learning next" });
  const first = learn.getByRole("listitem").first();
  await expect(first).toContainText("your project Trailmark");
  const skill = await first.locator("h3 > span").first().innerText();

  await page.getByRole("radio", { name: "Missing" }).click();
  await expect(page).toHaveURL(/\/skills\?show=missing$/);
  const wanted = page.getByRole("region", { name: "What listings ask for" });
  await wanted.getByRole("button", { name: /^Show all/ }).click();
  const row = wanted.getByRole("button", {
    name: new RegExp(`^${skill}\\s*, Not in your profile`),
  });
  await row.click();
  await expect(row).toHaveAttribute("aria-expanded", "true");
  await wanted.getByText("Required in").locator("..").getByRole("link").first().click();

  const listing = page.getByRole("dialog");
  await expect(listing.getByText(skill).first()).toBeVisible();
  await expect(listing.getByText("How the score came about")).toBeVisible();
});

test("compares the CV with a listing, and copies the command for it", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await visit(page, "/discover");
  await page.getByRole("searchbox").fill("Full-stack Intern");
  await page.getByRole("link", { name: "Full-stack Intern" }).click();
  await page.getByRole("dialog").getByRole("link", { name: "Compare with your CV" }).click();
  await expect(page).toHaveURL(/\/cv\?for=\d+$/);

  const advice = page.getByRole("region", { name: "What the listing asks for" });
  await expect(advice.getByRole("listitem").filter({ hasText: "TypeScript" })).toContainText(
    "Your CV shows it",
  );
  await expect(advice.getByRole("listitem").filter({ hasText: "React" })).toContainText(
    "Neither in your profile nor in your CV",
  );
  const file = page.getByRole("region", { name: "The file that is sent" });
  await expect(file.getByText(/^Version \d+, made for this listing$/)).toBeVisible();
  await expect(file.getByText("It has the usual headings")).toBeVisible();
  await expect(page.getByRole("article").getByText("Mira Halden")).toBeVisible();
  await expect(page.getByRole("main")).not.toContainText("mira@example.com");
  await expectAccessible(page);

  await page.getByRole("button", { name: /^Copy/ }).click();
  await expect(page.getByText("Copied")).toBeAttached();
  const command = await page.evaluate(() => navigator.clipboard.readText());
  expect(command).toMatch(/^internship-agent cv build \d+ --open$/);

  await page.getByRole("combobox", { name: /^CV for/ }).click();
  await page.getByRole("option", { name: "All listings" }).click();
  await expect(page).toHaveURL(/\/cv$/);
  await expect(advice).toBeHidden();
});

test("shows the same free hours on the profile and in a listing", async ({ page }) => {
  await visit(page, "/profile");
  const total = await page.getByText(/^\d+ h free for work$/).innerText();
  const counted = await page.getByText(/^\d+ h counted$/).allInnerTexts();
  const sum = counted.reduce((all, text) => all + parseInt(text), 0);
  expect(sum).toBe(parseInt(total));
  await visit(page, "/");
  await page.getByRole("link", { name: "Data Platform Intern" }).first().click();
  const week = page.getByRole("dialog").getByText(/^Needs \d+ h a week\. The commute leaves/);
  await expect(week).toContainText(`of your ${sum} free hours`);
});

test("goes back to the first page when a filter changes", async ({ page }) => {
  await visit(page, "/discover?page=2");
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await page.getByRole("combobox", { name: /^Work/ }).click();
  await page.getByRole("option", { name: "Remote" }).click();
  await expect(page).toHaveURL(/\/discover\?work=remote$/);
  await expect(page.getByRole("row", { name: /Remote/ }).first()).toBeVisible();
});

test("follows the theme of the computer", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await visit(page, "/settings");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

test.describe("on a touch screen", () => {
  test.use({ viewport: phone, hasTouch: true, isMobile: true });

  test("has controls that a finger can hit", async ({ page }) => {
    for (const path of ["/discover", "/applications", "/calendar", "/settings"]) {
      await visit(page, path);
      const controls = page
        .locator("main button, main input, main nav a, header button")
        .filter({ visible: true });
      for (const control of await controls.all()) {
        const box = await control.boundingBox();
        expect(box?.height, `${path}: ${await control.innerText()}`).toBeGreaterThanOrEqual(36);
      }
    }
  });

  test("shows score, state and date of an application", async ({ page }) => {
    await visit(page, "/applications");
    const card = page.getByRole("listitem").filter({ hasText: "Data Engineering Intern" });
    await expect(card).toContainText("92");
    await expect(card).toContainText("Delivery unconfirmed");
    await expect(card).toContainText(/[2-4] days ago/);
  });

  test("names every class of the week in full", async ({ page }) => {
    await visit(page, "/profile");
    const name = page.getByText("project, 14:00–16:00");
    await expect(name).toBeVisible();
    expect(await name.evaluate((one) => one.scrollWidth <= one.clientWidth)).toBe(true);
  });
});

test("filters applications by state", async ({ page }) => {
  await visit(page, "/applications");
  await page.getByRole("button", { name: /^Interview/ }).click();
  await expect(page.getByText(/^\d tracked opportunit/)).toBeVisible();
  const rows = page.getByRole("row", { name: /Interview/ });
  expect(await rows.count()).toBeGreaterThan(0);
  await expect(page.getByRole("row")).toHaveCount((await rows.count()) + 1);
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
  // Right after midnight, today has no request yet, and a bar of 0 is not drawn.
  await chart.locator(".recharts-bar-rectangle path").last().hover();
  await expect(chart.getByText(/2026|2027/)).toBeVisible();
  await chart.getByRole("button", { name: /Show as table/ }).click();
  await expect(chart.getByRole("row")).toHaveCount(31);
  await expectAccessible(page);
});

test("compares weeks and months", async ({ page }) => {
  await visit(page, "/analytics");
  const trends = page.getByRole("region", { name: "Over time" });
  await trends.locator(".recharts-bar-rectangle path").first().hover();
  await expect(trends.getByText(/–.*20\d\d/)).toBeVisible();
  const cost = trends
    .locator("div")
    .filter({ has: page.getByRole("heading", { name: /AI cost/ }) });
  // Which weeks have a request without a price depends on the day.
  const answer = await page.request.get("/api/v1/analytics");
  const { weeks } = (await answer.json()) as Analytics;
  const incomplete = weeks.findIndex(
    ({ ai_cost: { calls_without_price: missing } }) => missing > 0,
  );
  await cost.last().locator(".recharts-bar-rectangle path").nth(incomplete).hover();
  await expect(cost.last().getByText(/^≈ \$.*, incomplete$/)).toBeVisible();
  await trends.getByText("Months").click();
  await expect(page).toHaveURL(/by=months/);
  await trends.getByRole("button", { name: /Show as table/ }).click();
  await expect(trends.getByRole("rowheader").last()).toHaveText(/^[A-Z][a-z]+ 20\d\d$/);
  await page.getByRole("region", { name: "Where applications go" }).getByText("Sources").click();
  await expect(page.getByRole("row", { name: /^Greenhouse/ })).toBeVisible();
  await expectAccessible(page);
});

test("says so when the cost of a week is unknown", async ({ page }) => {
  await page.route("**/api/v1/analytics", async (route) => {
    const response = await route.fetch();
    const data = (await response.json()) as { weeks: { ai_cost: object }[] };
    for (const week of data.weeks.slice(1, 3)) {
      week.ai_cost = { usd: null, calls_without_price: 5 };
    }
    await route.fulfill({ response, json: data });
  });
  await visit(page, "/analytics");
  const trends = page.getByRole("region", { name: "Over time" });
  const chart = trends.locator(".recharts-wrapper").last();
  const { width = 0 } = (await chart.boundingBox()) ?? {};
  await chart.hover({ position: { x: width * 0.42, y: 60 } });
  await expect(trends.getByText("No prices")).toBeVisible();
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

for (const path of ["/", "/discover"]) {
  test(`${path} shows the earlier searches, and starts none in the demo`, async ({ page }) => {
    await choose(page, { theme: "dark", language: "en" });
    await visit(page, path);
    const panel = page.getByRole("region", { name: "Search for listings" });
    await expect(panel.getByRole("button", { name: "Search for new listings" })).toBeDisabled();
    await expect(panel).toContainText("The demo shows made-up searches");
    await panel.getByRole("button", { name: "Sources and history" }).click();
    await expect(panel.getByRole("row")).toHaveCount(21);
    await expect(panel.getByText(/sources were read completely/)).toBeVisible();
    await expectNothingCutOff(page);
    await expectAccessible(page);
  });
}

/** The demo never searches, so the answers of a running search are put in place here. */
for (const width of [1280, 390, 320]) {
  test(`a running search fits and is accessible at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await choose(page, { theme: "dark", language: "tr" });
    const answer = (await (await page.request.get("/api/v1/search")).json()) as SearchView;
    const failed = { provider: "workable", name: "Copperpine", listings: 0, problem: "refused" };
    const progress = {
      ...answer.progress,
      is_running: true,
      stage: "sources",
      readings: [...(answer.progress?.readings ?? []).slice(0, 5), failed],
    };
    await page.route("**/api/v1/search", (route) =>
      route.fulfill({ json: { ...answer, blocked: "running", progress } }),
    );
    await visit(page, "/discover");
    const panel = page.getByRole("region", { name: "İlan arama" });
    await expect(panel.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "6");
    await panel.getByRole("button", { name: "Kaynaklar ve geçmiş" }).click();
    await expect(panel).toContainText("Site şu an otomatik erişimi reddetti.");
    await expectNothingCutOff(page);
    await expectAccessible(page);
  });
}
