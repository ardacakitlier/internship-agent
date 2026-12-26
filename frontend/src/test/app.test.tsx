import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ApplicationDetail } from "@/api/client";
import { PAGES } from "@/layout/navigation";
import { language } from "@/lib/preferences";
import { openApp } from "./app";
import * as data from "./data";
import {
  analytics,
  applications,
  calendar,
  commute,
  cv,
  cvForListing,
  skills,
  emptyCalendar,
  emptyOverview,
  finishedSearch,
  interview,
  jobDetail,
  jobPage,
  job,
  keywords,
  overview,
  requirement,
  runningSearch,
  settings,
  usage,
} from "./data";
import { setScreen } from "./screen";

const PATHS = PAGES.map(({ path }) => path);

/** The page without the navigation around it. */
const main = async () => within(await screen.findByRole("main"));

describe("navigation", () => {
  it("opens every page of the menu", async () => {
    const app = openApp("/");
    const menu = await screen.findByRole("navigation", { name: "Main navigation" });
    for (const { path, name } of [...PAGES].reverse()) {
      const link = within(menu).getByRole("link", {
        name: new RegExp(`^${name.replace("usage", "AI usage")}$`, "i"),
      });
      await app.user.click(link);
      await waitFor(() => {
        expect(link).toHaveAttribute("aria-current", "page");
      });
      expect(app.address()).toBe(path);
      // The title follows in an effect, a moment after the page.
      await waitFor(() => {
        expect(document.title).toBe(`${app.title()} – InternOS`);
      });
    }
  });

  it("explains an unknown address", async () => {
    const app = openApp("/nowhere");
    await app.user.click(await (await main()).findByRole("link", { name: "Go to overview" }));
    await screen.findByRole("heading", { name: /Mira/ });
  });

  it("remembers the collapsed sidebar", async () => {
    const app = openApp("/settings");
    await app.user.click(await screen.findByRole("button", { name: "Collapse sidebar" }));
    expect(localStorage.getItem("internos.sidebar")).toBe("collapsed");
    expect(screen.getByRole("link", { name: "Discover" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("opens the menu on a phone and closes it after a choice", async () => {
    const app = openApp("/");
    await app.user.click(await screen.findByRole("button", { name: "Open navigation" }));
    const drawer = await screen.findByRole("dialog", { name: "Main navigation" });
    await app.user.click(within(drawer).getByRole("link", { name: "Profile" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(app.address()).toBe("/profile");
  });
});

describe("language and theme", () => {
  it("switches everything to Turkish and remembers it", async () => {
    const app = openApp("/");
    await screen.findByText("Strong matches");
    expect(document.documentElement.lang).toBe("en");
    await app.user.click(screen.getByRole("radio", { name: "Türkçe" }));
    expect(await screen.findByText("Güçlü eşleşmeler")).toBeInTheDocument();
    expect(screen.getByText("1.234")).toBeInTheDocument();
    expect(app.title()).toBe("Genel bakış");
    expect(document.documentElement.lang).toBe("tr");
    expect(localStorage.getItem("internos.language")).toBe("tr");
    expect(screen.getAllByText("Python Intern").length).toBeGreaterThan(0);
  });

  it("changes the theme from the settings page", async () => {
    const app = openApp("/settings");
    const group = within(await (await main()).findByRole("radiogroup", { name: "Theme" }));
    await app.user.click(group.getByRole("radio", { name: "Dark" }));
    expect(localStorage.getItem("internos.theme")).toBe("dark");
    expect(group.getByRole("radio", { name: "Dark" })).toBeChecked();
  });
});

describe("search for listings", () => {
  const panel = async () =>
    within(await screen.findByRole("region", { name: "Search for listings" }));
  const start = { name: "Search for new listings" };

  it.each(["/", "/discover"])("is on the page %s", async (path) => {
    openApp(path);
    const search = await panel();
    expect(search.getByRole("button", start)).toBeEnabled();
    const counts = ["found26", "new4", "repeated22", "suitable19"];
    const terms = search.getAllByRole("term").map((term) => term.parentElement?.textContent);
    expect(terms).toEqual(counts);
    expect(search.getByText("2 sources could not be read completely")).toBeInTheDocument();
  });

  it("starts, shows the sources, and refreshes the page when it is over", async () => {
    const app = openApp("/discover");
    const search = await panel();
    app.answers.search = runningSearch;
    await app.user.click(search.getByRole("button", start));
    const started = app.requests.filter(({ method }) => method !== "GET");
    expect(started.map(({ path, method }) => [path, method])).toEqual([["search", "POST"]]);
    expect(started[0]?.headers.get("x-internos")).toBe("1");

    expect(await search.findByRole("button", { name: "Searching…" })).toBeDisabled();
    const bar = search.getByRole("progressbar", { name: "Sources that were read" });
    expect(bar).toHaveAttribute("aria-valuenow", "3");
    expect(bar).toHaveAttribute("aria-valuemax", "5");
    expect(search.getByText("3 of 5 sources")).toBeInTheDocument();
    expect(search.getByText(/^26 internships .* Read last: Copperpine\.$/)).toBeInTheDocument();

    const before = app.requests.filter(({ path }) => path === "jobs").length;
    app.answers.search = { ...data.search, history: [{ ...finishedSearch, id: 8 }] };
    expect(await search.findByRole("button", start)).toBeEnabled();
    await waitFor(() => {
      expect(app.requests.filter(({ path }) => path === "jobs").length).toBeGreaterThan(before);
    });
  });

  it("lists what was read, why something failed, and the earlier searches", async () => {
    const app = openApp("/");
    const search = await panel();
    const details = search.getByRole("button", { name: "Sources and history" });
    expect(details).toHaveAttribute("aria-expanded", "false");
    expect(search.queryByRole("table")).not.toBeInTheDocument();
    await app.user.click(details);
    expect(details).toHaveAttribute("aria-expanded", "true");
    expect(search.getByText("3 of 5 sources were read completely")).toBeInTheDocument();
    const [failed] = search.getAllByRole("list");
    expect(failed).toHaveTextContent(
      /^Adzuna The key or password .*Copperpine \(Workable\)Some of/,
    );
    expect(search.getByText("Job alert emails, Oakthread")).toBeInTheDocument();
    const [, newest, oldest] = search.getAllByRole("row");
    expect(newest).toHaveTextContent(/Started here.*264 ?22 ?19|Started here.*2642219/);
    expect(oldest).toHaveTextContent(/–Not recorded11–Not recorded–Not recorded$/);
    expect(search.getByText(/It never applies, and it sends no email/)).toBeInTheDocument();
  });

  it.each([
    ["demo", /never uses the network/],
    ["profile", /internship-agent setup/],
  ] as const)("says why it cannot start: %s", async (blocked, text) => {
    openApp("/", { search: { ...data.search, blocked, sources: null } });
    const search = await panel();
    expect(search.getByRole("button", start)).toBeDisabled();
    expect(search.getByText(text)).toBeInTheDocument();
  });

  it("says when the next one can start", async () => {
    const next = new Date(2026, 11, 22, 14, 35).toISOString();
    openApp("/", { search: { ...data.search, blocked: "pause", next_at: next } });
    const search = await panel();
    expect(search.getByRole("button", start)).toBeDisabled();
    expect(search.getByText(/^You can search again at 2:35/)).toBeInTheDocument();
  });

  it.each([
    ["offline", "No source could be reached. Check your internet connection and try again."],
    ["failed", "The search stopped before it was finished. You can start it again."],
  ] as const)("does not hide a search that ended early: %s", async (stage, text) => {
    const progress = { ...runningSearch.progress, is_running: false, stage };
    openApp("/", { search: { ...data.search, progress } });
    const search = await panel();
    expect(search.getByText(text)).toBeInTheDocument();
    expect(search.getByRole("button", start)).toBeEnabled();
  });

  it.each([
    [[429, "search_too_soon"], "The last search was a few minutes ago. Please wait a little."],
    [[503, "profile_invalid"], /private\/profile.yaml has a mistake/],
    ["offline", /does not answer/],
  ] as const)("explains a refusal", async (answer, text) => {
    const refusal = answer === "offline" ? answer : ([...answer] as [number, string]);
    const app = openApp("/", { "POST search": refusal });
    const search = await panel();
    await app.user.click(search.getByRole("button", start));
    expect(await search.findByRole("alert")).toHaveTextContent(text);
  });

  it("invites to the first search", async () => {
    openApp("/", { overview: emptyOverview, search: { ...data.search, history: [] } });
    const search = await panel();
    expect(search.getByText("No search yet. It will read 52 sources.")).toBeInTheDocument();
    expect(screen.getByText(/^Press “Search for new listings” above/)).toBeInTheDocument();
  });

  it("starts nothing by itself", async () => {
    const app = openApp("/");
    await panel();
    await app.user.click(screen.getByRole("link", { name: "Discover" }));
    await screen.findByRole("table");
    expect(app.requests.every(({ method }) => method === "GET")).toBe(true);
  });
});

describe("overview", () => {
  it("shows the numbers of the API", async () => {
    openApp("/");
    expect(await screen.findByText("1,234")).toBeInTheDocument();
    expect(screen.getByText("24 in the last 7 days")).toBeInTheDocument();
    expect(screen.queryByText("Nothing waits for your answer.")).not.toBeInTheDocument();
    const usage = screen.getByRole("link", { name: /^AI usage today/ });
    expect(usage).toHaveTextContent("Readings 6 / 10");
    expect(usage).toHaveTextContent("Letters 1 / 3");
    expect(
      screen.getByText("Every day at 08:30 in Poland, if the daily run is on or the agent runs"),
    ).toBeInTheDocument();
    expect(screen.getByText("Search finished: 4 new listings, 1 suggested")).toBeInTheDocument();
    expect(screen.getByText("Application sent")).toBeInTheDocument();
  });

  it("says when there is no daily search", async () => {
    const app = openApp("/", {
      overview: { ...overview, run_at: null },
      settings: { ...settings, run_at: null },
    });
    expect(await screen.findByText("Off. Searches only when you ask for one")).toBeInTheDocument();
    await app.user.click(screen.getByRole("link", { name: "Settings" }));
    expect(await screen.findByText("Off (RUN_AT=off)")).toBeInTheDocument();
  });

  it("says when the daily run has stopped", async () => {
    openApp("/", { overview: { ...overview, overdue_since: "2026-12-18" } });
    const hint = await screen.findByText(/The last daily run that finished was on/);
    expect(hint).toHaveTextContent("18");
    expect(hint).toHaveTextContent("internship-agent daily");
  });

  it("says nothing about a daily run that works", async () => {
    openApp("/");
    await screen.findByText(/Every day at 08:30/);
    expect(screen.queryByText(/The last daily run that finished/)).not.toBeInTheDocument();
  });

  it("says exactly what waits for the student, and where to find it", async () => {
    const attention = {
      offered: 7,
      draft: 1,
      created: 3,
      failed: 0,
      unclear: 1,
      unconfirmed: 1,
      replies: 2,
      without_time: 1,
    };
    const app = openApp("/", { overview: { ...overview, attention } });
    const panel = within(await screen.findByRole("region", { name: "Needs your attention" }));
    const links = panel.getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "1 unconfirmed deliveryLook in Sent in Gmail first",
      "1 unclear draftLook in Drafts in Gmail first",
      "2 answers to readRead it in Gmail, then say what it means",
      "1 interview without a timeEnter it in Telegram with /calendar",
      "3 drafts in GmailNot sent. Send it yourself, then say so",
      "1 letter to approveCreate the Gmail draft or cancel",
      "7 suggestions to decide onApply or skip",
    ]);
    await app.user.click(links[0] as HTMLElement);
    await screen.findByRole("table");
    expect(app.lastQuery("applications")?.getAll("state")).toEqual(["unconfirmed"]);
  });

  it("opens the applications with an answer to read, and can leave that list", async () => {
    const page = {
      ...applications,
      items: [{ ...applications.items[0], open_reply: "interview" }],
    };
    const app = openApp("/", { applications: page });
    await app.user.click(await screen.findByRole("link", { name: /^1 answer to read/ }));
    const row = await screen.findByRole("row", { name: /Python Intern/ });
    expect(within(row).getByText("Answer to read")).toBeInTheDocument();
    expect(app.lastQuery("applications")?.get("group")).toBe("open_reply");
    await app.user.click(screen.getByRole("button", { name: /^With an answer to read/ }));
    await waitFor(() => {
      expect(app.lastQuery("applications")?.has("group")).toBe(false);
    });
  });

  it("invites to start when there is nothing yet, without made-up numbers", async () => {
    openApp("/", { overview: emptyOverview });
    expect(await screen.findByText("No internships yet")).toBeInTheDocument();
    expect(screen.getByText("Nothing waits for your answer.")).toBeInTheDocument();
    expect(screen.queryByText("Needs your attention")).not.toBeInTheDocument();
    expect(screen.getByText("Weekly numbers start after 7 recorded days")).toBeInTheDocument();
    expect(screen.getByText("Free mode makes no paid requests")).toBeInTheDocument();
    expect(screen.queryByText(/standing in for the AI/)).not.toBeInTheDocument();
  });

  it("says when the rules stand in for the AI", async () => {
    const fallback = { is_on: true, assessments: "day" as const, letters: null, problem: null };
    openApp("/", { overview: { ...overview, ai: { ...overview.ai, fallback } } });
    expect(await screen.findByText(/Today's readings are used up/)).toBeInTheDocument();
  });

  it("offers the chart as a table", async () => {
    const app = openApp("/");
    await app.user.click(
      await screen.findByRole("button", { name: "Found per day: Show as table" }),
    );
    const table = within(screen.getByRole("group", { name: "Found per day" })).getByRole("table");
    expect(within(table).getByRole("row", { name: "Dec 20 3" })).toBeInTheDocument();
  });
});

describe("discover", () => {
  it("lists what is known and names what is not", async () => {
    openApp("/discover");
    const known = await screen.findByRole("row", { name: /Python Intern/ });
    expect(known).toHaveAccessibleName(/^87 Python Intern/); // once, and not "87 87"
    expect(within(known).getByText("87")).toBeInTheDocument();
    expect(within(known).getByText("Letter ready")).toBeInTheDocument();
    const unknown = screen.getByRole("row", { name: /Mystery Trainee/ });
    expect(within(unknown).getByText("Not assessed yet")).toBeInTheDocument();
    expect(within(unknown).getByText("Company not stated")).toBeInTheDocument();
    expect(within(unknown).getAllByText("Not stated")).toHaveLength(3);
    expect(within(unknown).getByText("Not recorded")).toBeInTheDocument();
  });

  it("shows cards on a narrow screen", async () => {
    setScreen({ isWide: false });
    openApp("/discover");
    expect(await (await main()).findByRole("link", { name: "Python Intern" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("sends the filters of the address to the API", async () => {
    const app = openApp(
      "/discover?q=python&status=new&status=offered&work=remote&min_score=70&sort=company&page=2",
    );
    await screen.findByRole("table");
    const query = app.lastQuery("jobs");
    expect(query?.getAll("status")).toEqual(["new", "offered"]);
    expect(Object.fromEntries(query ?? [])).toMatchObject({
      q: "python",
      workplace: "remote",
      min_score: "70",
      sort: "company",
      order: "asc",
      page: "2",
    });
  });

  it("filters by the field of work, and counts the listings in it", async () => {
    const app = openApp("/discover");
    await screen.findByRole("table");
    await app.user.click(screen.getByRole("combobox", { name: /^Field/ }));
    const testing = await screen.findByRole("option", { name: "Testing" });
    expect(testing).toHaveTextContent("Testing2");
    await app.user.click(testing);
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.get("position")).toBe("testing");
    });
    expect(app.address()).toBe("/discover?field=testing");
  });

  it.each([true, false])("says what a listing states about itself (wide: %s)", async (isWide) => {
    setScreen({ isWide });
    const closed = { ...job, id: 3, title: "Old", listing: "closed", closes_on: "2026-12-30" };
    const open = { ...job, title: "Open", closes_on: "2026-12-30", beginners: "first_year" };
    openApp("/discover", { jobs: { ...jobPage([job]), items: [closed, open] } });
    const page = await main();
    expect(await page.findByText("No longer open")).toBeInTheDocument();
    expect(page.getAllByText("Apply by Dec 30")).toHaveLength(1);
    expect(page.getByText("Open to first-year students")).toBeInTheDocument();
  });

  it("lists exactly what the strong matches of the overview count", async () => {
    const app = openApp("/", { overview: { ...overview, strong_match_score: 85 } });
    await app.user.click(await screen.findByRole("link", { name: /^Strong matches/ }));
    await screen.findByRole("table");
    expect(app.address()).toBe("/discover?match=open&min_score=85");
    expect(app.lastQuery("jobs")?.toString()).toBe(
      "page=1&sort=score&order=desc&min_score=85&open_match=true",
    );
  });

  it("keeps the other filters when open matches are filtered further, or not any more", async () => {
    const app = openApp("/discover?match=open&min_score=80&work=remote&page=2");
    await screen.findByRole("table");
    await app.user.type(screen.getByRole("searchbox"), "data");
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.get("q")).toBe("data");
    });
    expect(app.lastQuery("jobs")?.get("open_match")).toBe("true");
    await app.user.click(screen.getByRole("button", { name: /^Open to apply/ }));
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.has("open_match")).toBe(false);
    });
    expect(app.address()).toBe("/discover?min_score=80&work=remote&q=data");
    expect(screen.queryByRole("button", { name: /^Open to apply/ })).not.toBeInTheDocument();
  });

  it("opens all top matches from the overview", async () => {
    const app = openApp("/");
    await app.user.click(await screen.findByRole("link", { name: "View all: Top matches" }));
    await screen.findByRole("table");
    expect(app.lastQuery("jobs")?.get("open_match")).toBe("true");
    await app.user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(app.address()).toBe("/discover");
  });

  it("ignores filters that do not exist", async () => {
    const app = openApp(
      "/discover?status=secret&min_score=abc&sort=id&page=-3&work=maybe&match=closed",
    );
    await screen.findByRole("table");
    expect(app.lastQuery("jobs")?.toString()).toBe("page=1&sort=score&order=desc");
  });

  it("searches after typing, and goes back to the first page", async () => {
    const app = openApp("/discover?page=3");
    await screen.findByRole("table");
    await app.user.type(screen.getByRole("searchbox"), "data");
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.get("q")).toBe("data");
    });
    expect(app.lastQuery("jobs")?.get("page")).toBe("1");
    const typed = app.requests.filter(({ path, query }) => path === "jobs" && query.has("q"));
    expect(typed.map(({ query }) => query.get("q"))).toEqual(["data"]);
  });

  it("filters by status with the keyboard", async () => {
    const app = openApp("/discover");
    await screen.findByRole("table");
    screen.getByRole("button", { name: /^Status/ }).focus();
    await app.user.keyboard("{Enter}");
    await app.user.click(await screen.findByRole("menuitemcheckbox", { name: /Suggested/ }));
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.get("status")).toBe("offered");
    });
    expect(screen.getByRole("menuitemcheckbox", { name: /Suggested/ })).toBeChecked();
  });

  it("moves between pages", async () => {
    const app = openApp("/discover", { jobs: jobPage([job], 60) });
    expect(await screen.findByText("Page 1 of 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await app.user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.get("page")).toBe("2");
    });
  });

  it("offers to clear filters that match nothing", async () => {
    const app = openApp("/discover?q=nothing", { jobs: jobPage([]) });
    const empty = await screen.findByText("No internship matches these filters");
    expect(empty).toBeInTheDocument();
    await app.user.click(
      (await main()).getAllByRole("button", { name: "Clear filters" })[0] as HTMLElement,
    );
    expect(app.address()).toBe("/discover");
    expect(screen.getByRole("searchbox")).toHaveValue("");
    expect(await screen.findByText("No internships yet")).toBeInTheDocument();
  });
});

describe("internship panel", () => {
  it("stays open when the search before it was only just typed", async () => {
    const app = openApp("/discover");
    const row = await screen.findByRole("link", { name: "Python Intern" });
    await app.user.type(screen.getByRole("searchbox"), "py");
    await app.user.click(row);
    await waitFor(() => {
      expect(app.address()).toContain("q=py");
    });
    expect(app.address()).toContain("job=1");
    expect(screen.getByRole("dialog", { name: /Python Intern/ })).toBeInTheDocument();
  });

  it("stays open when the search is reported before the listing is drawn", async () => {
    const app = openApp("/discover");
    const row = await screen.findByRole("link", { name: "Python Intern" });
    await app.user.type(screen.getByRole("searchbox"), "py");
    // Without `act`, as on a slow computer: the address has the listing, and the page not yet.
    row.click();
    while (!app.address().includes("job=1")) await Promise.resolve();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const start = performance.now();
    while (performance.now() - start < 300); // The time of the search is over when React goes on.
    await waitFor(() => {
      expect(app.address()).toContain("q=py");
    });
    expect(app.address()).toContain("job=1");
    expect(await screen.findByRole("dialog", { name: /Python Intern/ })).toBeInTheDocument();
  });

  it("opens from the list, keeps the filters, and closes with Escape", async () => {
    const app = openApp("/discover?q=python");
    await app.user.click(await screen.findByRole("link", { name: "Python Intern" }));
    expect(app.address()).toBe("/discover?q=python&job=1");
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText("20 h fit")).toBeInTheDocument();
    expect(panel.queryByText(/^Outdated/)).not.toBeInTheDocument();
    expect(panel.getByText("Read by AI")).toBeInTheDocument();
    expect(panel.getByText(/LinkedIn alert/)).toBeInTheDocument();
    expect(panel.getByText("Needs German")).toBeInTheDocument();
    await app.user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(app.address()).toBe("/discover?q=python");
    expect(screen.getByRole("link", { name: "Python Intern" })).toHaveFocus();
  });

  it("groups the requirements by whether they are met, with the listing's own words", async () => {
    openApp("/discover?job=1");
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText("Conditionally eligible")).toBeInTheDocument();
    expect(panel.getByText(/^The listing leaves something open/)).toBeInTheDocument();
    const inGroup = (name: string) =>
      within(panel.getByRole("list", { name }))
        .getAllByRole("listitem")
        .map((item) => item.textContent);
    expect(inGroup("Not met")).toEqual(["German is missingEnglish B2 and German B1"]);
    expect(inGroup("Not clear yet")).toEqual([
      "Graduation is openGraduating in 2028",
      "No office address",
    ]);
    expect(inGroup("Met")).toEqual(["20 h fit", "English is fineEnglish B2 and German B1"]);
    expect(inGroup("Nice to have")).toEqual(["French would be a plus"]);
    expect(inGroup("Good to know")).toEqual(["Flexible hours"]);
  });

  it("quotes a sentence about two requirements once", async () => {
    const quote = "English and Polish B2";
    const requirements = [
      requirement("language", "unmet", "No English", quote),
      requirement("language", "unmet", "No Polish", quote),
    ];
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, requirements } });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText("No Polish")).toBeInTheDocument();
    expect(panel.getAllByText(quote)).toHaveLength(1);
  });

  it("never calls a listing with an unmet requirement a strong match", async () => {
    const match = {
      score: 95,
      level: "ruled_out",
      eligibility: "not_eligible",
      assessed_by: "rules",
    };
    openApp("/discover?job=1", {
      jobs: { items: [{ ...job, match }], total: 1, page: 1, page_size: 25 },
      "jobs/1": { ...jobDetail, match },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("95").length).toBeGreaterThan(0);
    expect(panel.getByText("1 requirement is not met.")).toBeInTheDocument();
    expect(screen.getAllByText("Not eligible")).toHaveLength(2); // in the list and in the panel
    expect(screen.queryByText("Strong match")).not.toBeInTheDocument();
  });

  it("answers about the skills and about applying apart from each other", async () => {
    const unmet = (text: string) => requirement("language", "unmet", text);
    const requirements = [
      unmet("No Polish"),
      unmet("No German"),
      { ...unmet("No French"), is_optional: true },
    ];
    const match = { ...jobDetail.match, score: 88, level: "ruled_out" };
    const closed = { match: { ...match, eligibility: "not_eligible" }, requirements };
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, ...closed } });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    const answer = (name: string) => panel.getAllByText(name, { selector: "dt" })[0]?.parentElement;
    expect(answer("Technical match")).toHaveTextContent(/^Technical match88Read by AI$/);
    expect(answer("Eligibility")).toHaveTextContent("Not eligible2 requirements are not met.");
  });

  it("explains the requirements in Turkish too", async () => {
    language.set("tr");
    openApp("/discover?job=1");
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByRole("heading", { name: "Karşılanmayan" })).toBeInTheDocument();
    expect(panel.getByText("German is missing (tr)")).toBeInTheDocument();
    expect(panel.getByText("Koşullu uygun")).toBeInTheDocument();
  });

  it("says how to apply, and that the student types in the recipient", async () => {
    openApp("/discover?job=1", {
      "jobs/1": { ...jobDetail, description: "Send your CV to jobs@acme.example" },
    });
    const panel = await screen.findByRole("dialog");
    const answerTo = async (question: string) =>
      (await within(panel).findByText(question)).parentElement;
    expect(await answerTo("How to apply")).toHaveTextContent(/EmailThe listing asks for/);
    expect(await answerTo("Recipient of the draft")).toHaveTextContent(
      /Empty, you type it in.*InternOS never puts a recipient into a draft/,
    );
    expect(await answerTo("CV for this application")).toHaveTextContent("Version 2");
    expect(within(panel).getAllByText(/@acme\.example/)).toHaveLength(1);
    expect(panel.querySelector("a[href^='mailto:']")).toBeNull();
  });

  it("promises no draft for a company that takes applications only on its page", async () => {
    language.set("tr");
    const chosen_cv = { version: 5, is_for_listing: true };
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, method: "portal", chosen_cv } });
    const panel = within(await screen.findByRole("dialog"));
    expect(await panel.findByText("Yalnızca şirketin sayfası")).toBeInTheDocument();
    expect(panel.getByText(/InternOS bu ilan için Gmail taslağı hazırlamaz/)).toBeInTheDocument();
    expect(panel.queryByText("Boş, sen yazacaksın")).not.toBeInTheDocument();
    expect(panel.getByText("Sürüm 5, bu ilan için hazırlandı")).toBeInTheDocument();
  });

  it("does not call a copy of a listing official", async () => {
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, is_official: false } });
    const panel = within(await screen.findByRole("dialog"));
    expect(await panel.findByText(/does not lead to the company's own page/)).toBeInTheDocument();
    expect(panel.queryByRole("link", { name: /official/ })).not.toBeInTheDocument();
    expect(panel.getByRole("link", { name: /^Open original listing/ })).toBeInTheDocument();
  });

  it("says when the assessment is outdated", async () => {
    openApp("/?job=1", { "jobs/1": { ...jobDetail, profile_changed: true } });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText(/^Outdated: your profile has changed since/)).toBeInTheDocument();
    expect(panel.getByText("Python is used daily")).toBeInTheDocument();
  });

  const attempt = {
    changed_at: "2026-12-21T09:00:00Z",
    attempted_at: "2026-12-21T09:00:00Z",
  };

  it("explains a failed draft and what to do", async () => {
    const at = "2026-12-21T09:00:00Z";
    openApp("/applications?job=1", {
      "jobs/1": {
        ...jobDetail,
        application: "failed",
        application_detail: { ...attempt, state: "failed", problem: "login", is_retry_safe: true },
        history: [
          { kind: "creating", at, detail: null },
          { kind: "failed", at, detail: "login" },
        ],
        is_history_complete: false,
      },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("Gmail is not connected, or the sign-in has ended")).toHaveLength(2);
    expect(panel.getByText("Safe, because there is no draft")).toBeInTheDocument();
    expect(panel.getByText(/^Run internship-agent gmail on on your computer/)).toBeInTheDocument();
    expect(panel.getByText("Draft requested")).toBeInTheDocument();
    expect(panel.getByText(/^Earlier steps are missing/)).toBeInTheDocument();
  });

  it("invents no reason for an old failure", async () => {
    openApp("/applications?job=1", {
      "jobs/1": {
        ...jobDetail,
        application_detail: { ...attempt, state: "failed", problem: null, is_retry_safe: true },
      },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText("Reason").nextSibling).toHaveTextContent("Not recorded");
  });

  it("never says that a draft was sent", async () => {
    openApp("/applications?job=1", {
      "jobs/1": {
        ...jobDetail,
        application: "created",
        application_detail: { ...attempt, state: "created", problem: null, is_retry_safe: null },
        history: [{ kind: "created", at: "2026-12-21T09:00:00Z", detail: null }],
      },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("Draft in Gmail").length).toBeGreaterThan(0);
    expect(panel.getByText(/has not been sent\. Send it there yourself/)).toBeInTheDocument();
    expect(panel.getByText("Draft created in Gmail, not sent")).toBeInTheDocument();
    expect(panel.getByRole("link", { name: /Open the official listing/ })).toBeInTheDocument();
    expect(panel.queryByText(/Application sent|^Applied$/)).not.toBeInTheDocument();
  });

  it("asks to look before an unclear draft is created again", async () => {
    openApp("/applications?job=1", {
      "jobs/1": {
        ...jobDetail,
        application: "unclear",
        application_detail: { ...attempt, state: "unclear", problem: null, is_retry_safe: false },
      },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("Draft unclear").length).toBeGreaterThan(0);
    expect(panel.getByText(/^Not safe yet/)).toBeInTheDocument();
    expect(panel.getByText(/^Look in Drafts in Gmail/)).toBeInTheDocument();
  });

  it("never calls an unconfirmed email failed, or safe to repeat", async () => {
    openApp("/applications?job=1", {
      "jobs/1": {
        ...jobDetail,
        application: "unconfirmed",
        application_detail: {
          ...attempt,
          state: "unconfirmed",
          problem: null,
          is_retry_safe: false,
        },
      },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("Delivery unconfirmed").length).toBeGreaterThan(0);
    expect(panel.getByText(/^Not safe yet/)).toBeInTheDocument();
    expect(panel.getByText(/^Look in Sent in Gmail/)).toBeInTheDocument();
    expect(panel.queryByText("Reason")).not.toBeInTheDocument();
    expect(panel.queryByText(/could not be sent|did not leave/)).not.toBeInTheDocument();
  });

  it("shows a stranger's description as text, and opens the listing safely", async () => {
    openApp("/?job=1");
    const panel = await screen.findByRole("dialog", { name: /Python Intern/ });
    expect(within(panel).getByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument();
    expect(panel.querySelector("img")).toBeNull();
    const link = within(panel).getByRole("link", { name: /Open the official listing/ });
    expect(link).toHaveAttribute("href", "https://example.com/jobs/1");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("separates unknown from known", async () => {
    openApp("/discover?job=2");
    const panel = within(await screen.findByRole("dialog", { name: /Mystery Trainee/ }));
    expect(panel.getByText("The agent has not assessed this listing yet.")).toBeInTheDocument();
    expect(panel.getByText("This listing has no safe web link.")).toBeInTheDocument();
    expect(panel.getByRole("link")).toHaveAccessibleName("Compare with your CV"); // the only one
    expect(panel.getByText("The source gave no description.")).toBeInTheDocument();
    expect(panel.getAllByText("Not stated").length).toBeGreaterThan(2);
  });

  it("copes with an assistant that says the same thing twice", async () => {
    const complaints = vi.spyOn(console, "error").mockImplementation(() => {});
    const german = requirement("language", "unmet", "No German");
    openApp("/?job=1", {
      "jobs/1": { ...jobDetail, requirements: [german, german], reasons_against: ["Far", "Far"] },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("Far")).toHaveLength(2);
    expect(panel.getAllByText("No German")).toHaveLength(2);
    expect(complaints).not.toHaveBeenCalled();
  });

  it("has no control that sends or changes anything", async () => {
    openApp("/applications?job=1");
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    const names = panel.getAllByRole("button").map((button) => button.getAttribute("aria-label"));
    expect(names).toEqual(["Close"]);
    expect(panel.getByText(/This dashboard never applies or sends anything/)).toBeInTheDocument();
  });

  it("explains a listing that does not exist", async () => {
    openApp("/discover?job=99", { "jobs/99": [404, "job_not_found"] });
    const panel = within(await screen.findByRole("dialog"));
    expect(await panel.findByText(/This listing does not exist/)).toBeInTheDocument();
  });
});

describe("applications", () => {
  it("shows states and counts, and filters by state", async () => {
    const app = openApp("/applications");
    const row = await screen.findByRole("row", { name: /Python Intern/ });
    expect(within(row).getByText("Only on the company's page")).toBeInTheDocument();
    expect(within(row).getByText("Not recorded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "All 3" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("1 tracked opportunity")).toBeInTheDocument();
    await app.user.click(screen.getByRole("button", { name: "Suggested 2" }));
    await waitFor(() => {
      expect(app.lastQuery("applications")?.getAll("state")).toEqual(["offered"]);
    });
    expect(screen.queryByRole("button", { name: /^Rejection/ })).not.toBeInTheDocument();
  });

  it("keeps a chosen state without applications, so that it can be left again", async () => {
    openApp("/applications?state=rejection");
    expect(await screen.findByRole("button", { name: "Rejection 0" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("calls only submitted applications submitted", async () => {
    const app = openApp("/applications?group=submitted");
    expect(await screen.findByText("1 submitted application")).toBeInTheDocument();
    expect(app.lastQuery("applications")?.get("group")).toBe("submitted");
    expect(screen.getByRole("button", { name: "All 3" })).toHaveAttribute("aria-pressed", "false");
    await app.user.click(screen.getByRole("button", { name: "Suggested 2" }));
    expect(await screen.findByText("1 tracked opportunity")).toBeInTheDocument();
    expect(app.lastQuery("applications")?.has("group")).toBe(false);
  });

  it("calls an answer a guess until the student has read it", async () => {
    openApp("/applications?job=1", {
      "jobs/1": {
        ...jobDetail,
        status: "applied",
        application: "applied",
        application_detail: {
          ...(jobDetail.application_detail as ApplicationDetail),
          state: "applied",
          open_reply: "rejection",
        },
        history: [{ kind: "answered", at: "2026-12-21T09:00:00Z", detail: "rejection" }],
      },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText(/It seems to be a rejection/)).toBeInTheDocument();
    expect(panel.getByText(/Rules on your computer guessed this/)).toBeInTheDocument();
    expect(panel.getByText("An answer arrived")).toBeInTheDocument();
    expect(panel.getByText("Seems to be a rejection")).toBeInTheDocument();
    expect(panel.getByText(/with \/applications/)).toBeInTheDocument();
    expect(panel.getAllByText("Applied").length).toBeGreaterThan(0);
    expect(panel.queryByText("Rejection")).not.toBeInTheDocument();
  });

  it("keeps the match score on a narrow screen", async () => {
    setScreen({ isWide: false });
    openApp("/applications");
    const link = await (await main()).findByRole("link", { name: "Python Intern" });
    const card = within(link.closest("li") as HTMLElement);
    expect(card.getByText("87")).toBeInTheDocument();
    expect(card.getByText("Applied")).toBeInTheDocument();
  });
});

describe("AI usage", () => {
  it("shows limits, tokens and an estimate that is not called a bill", async () => {
    openApp("/usage");
    expect((await screen.findAllByText("4 left")).length).toBe(2);
    expect(screen.getAllByText("12,345")).toHaveLength(2);
    expect(screen.getByText("≈ $0.034")).toBeInTheDocument();
    const cost = screen.getByRole("row", { name: /^Estimated cost/ });
    expect(cost).toHaveAccessibleName(/≈ \$0.034 ?Incomplete ≈ \$1.50$/);
    expect(
      screen.getByText("Today: 1 request without a price is not included"),
    ).toBeInTheDocument();
    expect(screen.getByText(/not a bill/)).toBeInTheDocument();
    expect(screen.getByText(/Today's letters are used up/)).toBeInTheDocument();
    expect(
      screen.getByText("The last AI request failed: Claude could not be reached"),
    ).toBeInTheDocument();
    expect(screen.getByText(/midnight in Europe\/Warsaw/)).toBeInTheDocument();
  });

  it("invents no cost without prices", async () => {
    const cost = { usd: null, calls_without_price: 3 };
    openApp("/usage", {
      usage: {
        ...usage,
        has_prices: false,
        today: { ...usage.today, cost },
        month: { ...usage.month, cost },
      },
    });
    expect(await screen.findAllByText("No prices")).toHaveLength(2);
    expect(screen.getByText(/Add AI_PRICES/)).toBeInTheDocument();
    expect(screen.queryByText(/\$/)).not.toBeInTheDocument();
  });

  it("asks for another period", async () => {
    const app = openApp("/usage");
    await app.user.click(await screen.findByRole("radio", { name: "90 days" }));
    await waitFor(() => {
      expect(app.lastQuery("usage")?.get("days")).toBe("90");
    });
  });
});

describe("analytics", () => {
  const region = async (name: RegExp) =>
    within(await (await main()).findByRole("region", { name }));

  it("shows how often applications are answered", async () => {
    openApp("/analytics");
    const page = await main();
    expect(await page.findByText("6 of 12 applications")).toBeInTheDocument();
    expect(page.getByText("3 of 12 applications")).toBeInTheDocument();
    expect(page.getByText("25%")).toBeInTheDocument();
    expect(page.getByText("0%")).toBeInTheDocument(); // Twelve without an offer is a result.
    expect(page.queryByText(/Percentages appear/)).not.toBeInTheDocument();
    expect(page.getByRole("link", { name: /Submitted applications/ })).toHaveAttribute(
      "href",
      "/applications?group=submitted",
    );
    const course = within(page.getByRole("region", { name: "From listing to application" }));
    expect(course.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
      "Found40",
      "Suggested to you2460% of the listings",
      "Letter written1458% of the suggestions",
      "Applied1250% of the suggestions",
    ]);
  });

  it("gives no percentage for a handful of applications", async () => {
    const course = analytics.course.map((one) =>
      one.step === "applied"
        ? { ...one, count: 4, percent: null }
        : one.base === "applied"
          ? { ...one, count: 1, base_count: 4, percent: null }
          : one,
    );
    openApp("/analytics", { analytics: { ...analytics, course } });
    const page = await main();
    expect(await page.findAllByText("1 of 4 applications")).toHaveLength(3);
    expect(page.getByText(/appear from 10 applications on/)).toBeInTheDocument();
    expect(page.queryByText("25%")).not.toBeInTheDocument();
  });

  it("names the applications that nobody answers", async () => {
    const app = openApp("/analytics");
    const answers = await region(/^How long answers take/);
    expect(answers.getByText("5.5 days")).toBeInTheDocument();
    expect(answers.getByText("1 and 12 days")).toBeInTheDocument();
    expect(answers.getByRole("link", { name: "2" })).toHaveAttribute(
      "href",
      "/applications?group=open_reply",
    );
    expect(answers.getAllByRole("listitem")).toHaveLength(4);
    await app.user.click(answers.getByRole("button", { name: "Show all 5" }));
    expect(answers.getAllByRole("listitem")).toHaveLength(5);
    await app.user.click(answers.getByRole("link", { name: "Python Intern" }));
    expect(app.address()).toBe("/analytics?job=1");
  });

  it("compares weeks, also as a table", async () => {
    const app = openApp("/analytics");
    const trends = await region(/^Over time/);
    await app.user.click(trends.getByRole("button", { name: "Over time: Show as table" }));
    const head = "Week from Listings found Suggested to you Applications Answers AI requests";
    for (const name of [
      `${head} Estimated AI cost`,
      "Dec 14 4 3 2 1 8 ≈ $0.25, incomplete",
      "Dec 21 1 1 0 0 0 ≈ $0.00",
    ]) {
      expect(trends.getByRole("row", { name })).toBeInTheDocument();
    }
    await app.user.click(trends.getByRole("radio", { name: "Months" }));
    expect(app.address()).toBe("/analytics?by=months");
    expect(await screen.findByText("The chart starts with the first full month.")).toBeVisible();
  });

  it("groups by company, position and source", async () => {
    const app = openApp("/analytics");
    const groups = await region(/^Where applications go/);
    expect(groups.getByRole("row", { name: "Amberline 3 1 2 1 1" })).toBeInTheDocument();
    expect(groups.getByRole("link", { name: "B&B" })).toHaveAttribute("href", "/discover?q=b%26b");
    expect(groups.getByText("1 listing does not name its company.")).toBeInTheDocument();
    expect(groups.getAllByRole("row")).toHaveLength(9);
    await app.user.click(groups.getByRole("button", { name: "Show all 9" }));
    expect(groups.getAllByRole("row")).toHaveLength(10);

    await app.user.click(groups.getByRole("radio", { name: "Positions" }));
    expect(await groups.findByRole("row", { name: "Backend 5 1 0 0 0" })).toBeInTheDocument();
    await app.user.click(groups.getByRole("radio", { name: "Sources" }));
    expect(app.address()).toBe("/analytics?group=sources");
    expect(await groups.findByRole("row", { name: /^linkedin.com/i })).toBeInTheDocument();
  });

  it("shows what the AI cost, and what is missing in it", async () => {
    openApp("/analytics");
    const ai = await region(/^What the AI cost/);
    expect(ai.getByRole("row", { name: "Writing letters 8 $0.13 $1.00" })).toBeInTheDocument();
    expect(ai.queryByText("Changing letters")).not.toBeInTheDocument();
    expect(ai.getByText("≈ $1.20, incomplete")).toBeInTheDocument();
    expect(ai.getByText("≈ $0.10")).toBeInTheDocument();
    expect(ai.getByText(/2 requests without a known price are not included/)).toBeInTheDocument();
  });

  it("never shows an unknown cost as zero", async () => {
    const [first, last] = analytics.weeks;
    const weeks = [{ ...first, ai_cost: { usd: null, calls_without_price: 8 } }, last];
    const app = openApp("/analytics", { analytics: { ...analytics, weeks } });
    const trends = await region(/^Over time/);
    expect(trends.getByText(/a bar can be missing or too low/)).toBeInTheDocument();
    await app.user.click(trends.getByRole("button", { name: "Over time: Show as table" }));
    expect(trends.getByRole("row", { name: "Dec 14 4 3 2 1 8 No prices" })).toBeInTheDocument();
    expect(trends.getByRole("row", { name: "Dec 21 1 1 0 0 0 ≈ $0.00" })).toBeInTheDocument();
  });

  it("invents nothing without prices or AI", async () => {
    const none = { usd: null, calls_without_price: 20 };
    const { ai, weeks } = analytics;
    const view = openApp("/analytics", {
      analytics: {
        ...analytics,
        weeks: weeks.map((one) => ({ ...one, ai_cost: none })),
        ai: {
          has_prices: false,
          requests: 20,
          cost: none,
          usd_per_application: null,
          operations: ai.operations.map((one) => ({ ...one, cost: none, usd_each: null })),
        },
      },
    });
    const withoutPrices = await region(/^What the AI cost/);
    expect(withoutPrices.getByText("No prices")).toBeInTheDocument();
    expect(withoutPrices.getByText(/Add AI_PRICES/)).toBeInTheDocument();
    expect(screen.queryByText("Estimated AI cost")).not.toBeInTheDocument();
    expect((await main()).queryByText(/\$/)).not.toBeInTheDocument();
    view.unmount();

    openApp("/analytics", {
      analytics: {
        ...analytics,
        ai: {
          ...ai,
          requests: 0,
          operations: ai.operations.map((one) => ({ ...one, count: 0 })),
        },
      },
    });
    expect(await (await region(/^What the AI cost/)).findByText(/No AI request/)).toBeVisible();
    expect(screen.queryByText("AI requests")).not.toBeInTheDocument();
  });

  it("starts empty", async () => {
    const course = analytics.course.map((one) => ({ ...one, count: 0, percent: null }));
    openApp("/analytics", { analytics: { ...analytics, course } });
    expect(await (await main()).findByText("No internships yet")).toBeInTheDocument();
  });
});

describe("commute", () => {
  it("compares work at home, in between and in the office", async () => {
    const app = openApp("/commute");
    const page = await main();
    const compare = within(await page.findByRole("region", { name: /^Remote, hybrid/ }));
    const [remote, hybrid, office] = compare.getAllByRole("listitem");
    expect(remote).toHaveTextContent("One wayNo tripOn the wayNo tripMatch scoreNot lowered");
    expect(hybrid).toHaveTextContent("One way40 minOn the way2.7 h a weekMatch score2 points less");
    expect(office).toHaveTextContent("0 internshipsStrong match0One wayNot stated");
    expect(within(office as HTMLElement).queryByRole("link")).not.toBeInTheDocument();
    await app.user.click(compare.getByRole("link", { name: "1 internship" }));
    await screen.findByRole("table");
    expect(app.address()).toBe("/discover?match=open&work=hybrid");
    expect(app.lastQuery("jobs")?.get("workplace")).toBe("hybrid");
  });

  it("lists every trip with its number on the map", async () => {
    openApp("/commute");
    const page = await main();
    const trips = within(await page.findByRole("region", { name: "Trips to open listings" }));
    const [first, second] = trips.getAllByRole("listitem");
    expect(first).toHaveTextContent("Number on the map: 1Python Intern40 min");
    for (const fact of ["2 days a week in the office", "18 min from university", "2 points less"]) {
      expect(first).toHaveTextContent(fact);
    }
    expect(within(second as HTMLElement).getByLabelText("Outside the map")).toBeInTheDocument();
    expect(second).not.toHaveTextContent("points");
    expect(trips.getByText(/^1 more listing does not say/)).toBeInTheDocument();
  });

  it("does not claim a timetable in the demo", async () => {
    const health = { status: "ok", is_demo: true, version: "0.3.0", has_database: true };
    openApp("/commute", { health });
    expect(await screen.findByText(/^Only estimated from the distance/)).toBeInTheDocument();
    expect(screen.queryByText(/^By public transport/)).not.toBeInTheDocument();
  });

  it("describes the map in words and names every shade", async () => {
    openApp("/commute");
    const map = await screen.findByRole("img", { name: /^Map of Warsaw/ });
    const names = [...map.querySelectorAll("title")].map((title) => title.textContent);
    expect(names).toEqual(["Up to 20", "20 to 30", "Over 30"]);
    expect(map.querySelectorAll("path")[2]).toHaveAttribute("d", "M2 1h1v1h-1zM3 2h1v1h-1z");
  });

  it("says what is missing before the first search and without a university", async () => {
    const empty = { map: null, trips: [], spots: [], without_address: 0, knows_campus: false };
    openApp("/commute", { commute: { ...commute, ...empty } });
    expect(await screen.findByText("No travel times yet")).toBeInTheDocument();
    expect(screen.getByText("No office address known")).toBeInTheDocument();
    expect(screen.getByText(/With “campus” in your profile/)).toBeInTheDocument();
  });

  it("says when trips are out of date, and does not guess old points", async () => {
    const [remote, hybrid, office] = commute.groups;
    const [first, second] = commute.trips;
    if (!hybrid || !first) throw new Error("the sample changed");
    const old = { ...first, commute: { ...first.commute, points: null } };
    openApp("/commute", {
      commute: {
        ...commute,
        groups: [remote, { ...hybrid, points: null }, office],
        trips: [old, second],
        outdated: 1,
      },
    });
    const page = await main();
    expect(await page.findByText(/^1 of these listings was judged with an earlier/)).toBeVisible();
    const [, middle] = within(page.getByRole("region", { name: /^Remote, hybrid/ })).getAllByRole(
      "listitem",
    );
    expect(middle).toHaveTextContent("Match scoreNot recorded");
    expect(page.queryByText(/points? less/)).not.toBeInTheDocument();
  });

  it("asks for the setup when there is no profile", async () => {
    openApp("/commute", { commute: [404, "profile_missing"] });
    expect(await screen.findByText(/internship-agent setup/)).toBeInTheDocument();
  });

  it("shows the trip in the listing", async () => {
    const [trip] = commute.trips;
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, ...trip } });
    const panel = await screen.findByRole("dialog");
    await within(panel).findByText("From university");
    expect(panel).toHaveTextContent("WorkHybrid, 2 days a week in the office");
    expect(panel).toHaveTextContent("On the way2.7 h a week");
    expect(panel).toHaveTextContent("Match score2 points less");
  });

  it("says when to leave for an interview", async () => {
    const [first] = calendar.interviews;
    const interviews = [{ ...first, travel_minutes: 25, leave_at: "14:55" }];
    openApp("/calendar", { calendar: { ...calendar, interviews } });
    expect(await screen.findByText(/^About 25 min from home\. Leave at 14:55/)).toBeInTheDocument();
  });
});

describe("skills", () => {
  it("counts what listings ask for, and shows where", async () => {
    const app = openApp("/skills");
    const page = await main();
    expect(await page.findByText(/^5 open listings are within your languages/)).toHaveTextContent(
      "In 2 of them, you have every technology they require.",
    );
    const wanted = within(page.getByRole("region", { name: "What listings ask for" }));
    const names = wanted.getAllByRole("button", { expanded: false }).map((one) => one.textContent);
    expect(names).toEqual([
      "Python, In your profile,3 listings",
      "Docker, Not in your profile,2 listings",
      "JavaScript, In your profile,1 listing",
    ]);
    await app.user.click(wanted.getByRole("button", { name: /^Docker/ }));
    expect(wanted.getByRole("button", { name: /^Docker/, expanded: true })).toBeInTheDocument();
    expect(wanted.getByText("Required in").parentElement).toHaveTextContent("Python Intern");
    const liked = wanted.getByText("Nice to have in").parentElement;
    expect(liked).toHaveTextContent("Data Intern Company not stated");
    await app.user.click(wanted.getByRole("link", { name: "Python Intern" }));
    expect(app.address()).toBe("/skills?job=1");
  });

  it("says which skill covers another, and which nobody asks for", async () => {
    const app = openApp("/skills");
    const wanted = within(await screen.findByRole("region", { name: "What listings ask for" }));
    await app.user.click(wanted.getByRole("button", { name: /^JavaScript/ }));
    expect(wanted.getByText(/Covered by TypeScript in your profile/)).toBeInTheDocument();
    expect(wanted.getByText(/in none of these listings: Fusion 360\./)).toBeInTheDocument();
    expect(wanted.getByText("1 listing names no technology.")).toBeInTheDocument();
  });

  it("keeps the choice of missing skills in the address", async () => {
    const app = openApp("/skills");
    const wanted = within(await screen.findByRole("region", { name: "What listings ask for" }));
    await app.user.click(wanted.getByRole("radio", { name: "Missing" }));
    expect(app.address()).toBe("/skills?show=missing");
    expect(wanted.getByRole("button", { name: /^Docker/ })).toBeInTheDocument();
    expect(wanted.queryByRole("button", { name: /^Python/ })).not.toBeInTheDocument();
  });

  it("shows a long list in two steps", async () => {
    const [first] = skills.wanted;
    if (!first) throw new Error("the sample changed");
    const many = Array.from({ length: 14 }, (_, index) => ({ ...first, name: `Skill ${index}` }));
    const app = openApp("/skills", { skills: { ...skills, wanted: many } });
    const wanted = within(await screen.findByRole("region", { name: "What listings ask for" }));
    expect(wanted.getAllByRole("button", { name: /^Skill/ })).toHaveLength(12);
    await app.user.click(wanted.getByRole("button", { name: "Show all 14" }));
    expect(wanted.getAllByRole("button", { name: /^Skill/ })).toHaveLength(14);
  });

  it("gives reasons for the next thing to learn", async () => {
    openApp("/skills");
    const learn = within(await screen.findByRole("region", { name: "Worth learning next" }));
    const step = learn.getByRole("heading", { name: /^Docker/ }).closest("li");
    for (const reason of [
      "Missing for 1 listing. Nice to have in 1 more.",
      "Podman would do as well.",
      "You have a head start with Linux.",
      "Nothing else would be missing inPython Intern Quillstack",
      "get your project Trailmark running with Docker",
    ]) {
      expect(step).toHaveTextContent(reason);
    }
  });

  it("explains itself without listings, without gaps and without a profile", async () => {
    const none = { wanted: [], learn: [], listings: [] };
    const empty = openApp("/skills", { skills: { ...skills, ...none } });
    expect(await screen.findByText("No skills to compare yet")).toBeInTheDocument();
    empty.unmount();
    const complete = openApp("/skills", { skills: { ...skills, learn: [] } });
    expect(await screen.findByText("Nothing is missing")).toBeInTheDocument();
    complete.unmount();
    openApp("/skills", { skills: [404, "profile_missing"] });
    expect(await screen.findByText(/internship-agent setup/)).toBeInTheDocument();
  });

  it("compares the skills in a listing", async () => {
    openApp("/discover?job=1");
    const panel = within(await screen.findByRole("dialog"));
    const row = (await panel.findByText("Skills", { selector: "dt" })).parentElement;
    expect(row).toHaveTextContent(
      "Python (beginner), In your profileJava or Kotlin, Not in your profile" +
        "Nice to haveDocker, Not in your profile",
    );
  });

  it("explains a score that the AI gave, one from words, and an outdated one", async () => {
    const byAi = openApp("/discover?job=1");
    const title = { name: "How the score came about" };
    const parts = async () => (await screen.findByRole("heading", title)).parentElement;
    expect(await parts()).toHaveTextContent("Skills and interests91Long trip4 points less");
    expect(await parts()).toHaveTextContent("The AI judged skills and interests");
    byAi.unmount();

    const match = { score: 58, level: "weak", assessed_by: "rules" };
    const score = { skills: 58, commute: 0, minimum: 60, keywords };
    const byRules = openApp("/discover?job=1", { "jobs/1": { ...jobDetail, match, score } });
    expect(await parts()).toHaveTextContent(
      "Every listing starts with30Skills23 / 55Interests (backend)5 / 15Long tripNot lowered" +
        "Technical match58Your minimum for a recommendation60",
    );
    byRules.unmount();

    const outdated = { ...score, keywords: null };
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, match, score: outdated } });
    expect(await parts()).toHaveTextContent("with an earlier profile or earlier rules");
  });
});

describe("how the skills were counted", () => {
  const match = { score: 58, level: "weak", assessed_by: "rules" };
  const open = (parts: object) => {
    const score = { skills: 58, commute: 0, minimum: 60, keywords: { ...keywords, ...parts } };
    return openApp("/discover?job=1", { "jobs/1": { ...jobDetail, match, score } });
  };
  const list = async () =>
    (await screen.findByText(/^(How the skills|Beceriler nasıl)/)).parentElement;

  it("shows each skill with its weight, its level and the gaps", async () => {
    open({});
    expect(await list()).toHaveTextContent(
      "PythonRequired. You have Python, beginner6 / 10" +
        "SQLRequired. You have SQL. Your profile gives no level, so it counts as intermediate8 / 10" +
        "Java or KotlinRequired. Not in your profile0 / 10" +
        "DockerNice to have. Not in your profile0 / 4" +
        "Total14 / 34" +
        "Points for skills: 55 × 14 / 34 = 23 (rounded).",
    );
    expect(await list()).toHaveTextContent("it does not stop you from applying");
    expect(await list()).not.toHaveTextContent("very few skills");
  });

  it("explains it in Turkish too", async () => {
    language.set("tr");
    open({});
    expect(await list()).toHaveTextContent("Zorunlu. Sende: Python, başlangıç6 / 10");
    expect(await list()).toHaveTextContent("Eksik beceri puanı düşürür ama başvurmana engel");
  });

  it("says so when a listing names one skill, or none", async () => {
    const one = open({ skills: keywords.skills.slice(0, 1), worth: 6, asked: 20, for_skills: 17 });
    expect(await list()).toHaveTextContent("names very few skills, so they were counted out of 20");
    one.unmount();
    open({ skills: [], worth: 0, asked: 20, for_skills: 0 });
    expect(await screen.findByText(/skills brought no points/)).toBeInTheDocument();
  });
});

describe("calendar", () => {
  it("shows the week with the clash, and where to go", async () => {
    const app = openApp("/calendar");
    expect(await screen.findByText("10 h still free this week")).toBeInTheDocument();
    const list = within(screen.getByRole("region", { name: "Interviews" }));
    expect(list.getByText("Thu, Dec 24, 11:00–12:00")).toBeInTheDocument();
    expect(list.getByText("At the same time: Class (08:00–12:00)")).toBeInTheDocument();
    for (const [name, href] of [
      [/^Open the meeting/, interview.link],
      [/^Add to Google Calendar/, interview.google_link],
    ] as const) {
      const link = list.getByRole("link", { name });
      expect(link).toHaveAttribute("href", href);
      expect(link).toHaveAttribute("rel", "noopener noreferrer nofollow");
    }
    expect(list.getByRole("link", { name: "Download (.ics)" })).toHaveAttribute(
      "href",
      "/api/v1/calendar/interviews.ics",
    );
    expect(list.getByText("The time is missing")).toBeInTheDocument();
    expect(screen.getByText("Linked calendar")).toBeInTheDocument();

    const day = within(screen.getByRole("region", { name: /24/ }));
    const [lesson, meeting] = day.getAllByRole("listitem");
    expect(lesson).toHaveTextContent("Class: 08:00–12:00 Class");
    expect(meeting).toHaveTextContent("At the same time: Class");
    await app.user.click(day.getByRole("link", { name: "Python Intern" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(app.address()).toBe("/calendar?job=1");
  });

  it("asks for the week in the address, and for nothing that is not a date", async () => {
    const app = openApp("/calendar?week=2026-12-28&job=x");
    await screen.findByRole("heading", { name: /Dec 21/ });
    expect(app.lastQuery("calendar")?.toString()).toBe("week=2026-12-28");
    await app.user.click(screen.getByRole("link", { name: "Previous week" }));
    await waitFor(() => {
      expect(app.lastQuery("calendar")?.get("week")).toBe("2026-12-14");
    });
    await app.user.click(screen.getByRole("link", { name: "This week" }));
    await waitFor(() => {
      expect(app.lastQuery("calendar")?.has("week")).toBe(false);
    });
    app.unmount();
    const other = openApp("/calendar?week=yesterday");
    await screen.findByRole("heading", { name: /Dec 21/ });
    expect(other.lastQuery("calendar")?.has("week")).toBe(false);
  });

  it("is a list on a phone", async () => {
    setScreen({ isWide: false });
    openApp("/calendar");
    const week = within(await screen.findByRole("region", { name: "Your week" }));
    expect(week.getByRole("heading", { name: /Wed, Dec 23, today/ })).toBeInTheDocument();
    expect(week.getByText("Databases report due")).toBeInTheDocument();
    expect(week.getByText("At the same time: Class (08:00–12:00)")).toBeInTheDocument();
    expect(week.getAllByText("Nothing planned")).toHaveLength(5);
  });

  it("tells how to begin when there is nothing yet", async () => {
    openApp("/calendar", { calendar: emptyCalendar });
    expect(await screen.findByText(/No interviews yet/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Download/ })).not.toBeInTheDocument();
    expect(screen.getByText(/internship-agent calendar import/)).toBeInTheDocument();
  });

  it("needs a profile, and says so", async () => {
    openApp("/calendar", { calendar: [404, "profile_missing"] });
    expect(await (await main()).findByText("No profile yet")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("puts the next interview on the overview and in the listing", async () => {
    const app = openApp("/", {
      overview: { ...overview, next_interview: interview },
      "jobs/1": { ...jobDetail, interview },
      calendar,
    });
    const link = await screen.findByRole("link", { name: /^Next interview: Thu, Dec 24, 11:00/ });
    await app.user.click(link);
    expect(app.address()).toBe("/calendar?week=2026-12-24");
    app.unmount();
    openApp("/discover?job=1", { "jobs/1": { ...jobDetail, interview } });
    const panel = within(await screen.findByRole("dialog"));
    expect(await panel.findByText("Thu, Dec 24, 11:00–12:00")).toBeInTheDocument();
  });
});

describe("profile and settings", () => {
  it("draws the week from the API's own numbers", async () => {
    openApp("/profile");
    expect(await screen.findByText("8 h free for work")).toBeInTheDocument();
    expect(screen.getByText("10 h free")).toBeInTheDocument();
    expect(screen.getByText("8 h counted")).toBeInTheDocument();
    expect(screen.getByText("1 h free")).toBeInTheDocument();
    expect(screen.getByText("too short to count")).toBeInTheDocument();
    expect(screen.getByText("labs, 09:00–17:00")).toBeInTheDocument();
    expect(screen.getByText("CV file not found")).toBeInTheDocument();
    expect(screen.getByText("Nothing added")).toBeInTheDocument();
  });

  it("tells a new student how to start, and does not call it an error", async () => {
    openApp("/profile", { profile: [404, "profile_missing"] });
    expect(await (await main()).findByText("No profile yet")).toBeInTheDocument();
    expect(screen.getByText(/internship-agent setup/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows what is configured, and no value of it", async () => {
    openApp("/settings", { settings: { ...settings, is_demo: true } });
    expect(await (await main()).findByText("Filled in, not checked")).toBeInTheDocument();
    expect(screen.getByText("Not configured")).toBeInTheDocument();
    expect(screen.getByText("Incomplete")).toBeInTheDocument();
    expect(
      screen.getByText("Test mode: drafts are saved as files. Gmail is not connected"),
    ).toBeInTheDocument();
    expect(screen.getByText("10 a day, 200 a month")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /API documentation/ })).toHaveAttribute(
      "href",
      "/api-docs/index.html",
    );
  });

  it("tells a recorded success from a recorded failure", async () => {
    const at = new Date(Date.now() - 2 * 3_600_000).toISOString();
    const integrations = [
      { name: "telegram", state: "configured", last_use: { worked: true, at } },
      { name: "gmail", state: "configured", last_use: { worked: false, at } },
    ];
    openApp("/settings", { settings: { ...settings, integrations } });
    expect(await (await main()).findByText("Worked 2 hours ago")).toBeInTheDocument();
    expect(screen.getByText("Failed 2 hours ago")).toBeInTheDocument();
  });

  it("marks the demo clearly", async () => {
    openApp("/settings", {
      health: { status: "ok", is_demo: true, version: "0.3.0", has_database: true },
    });
    expect(await screen.findByRole("button", { name: /Demo.*made up/ })).toBeInTheDocument();
  });
});

describe("loading and errors", () => {
  it.each(PATHS)("says that %s is loading", async (path) => {
    const name = path === "/" ? "overview" : path.slice(1).replace("discover", "jobs");
    openApp(path, { [name]: "wait" });
    expect(await (await main()).findByRole("status")).toHaveTextContent("Loading");
  });

  it.each([
    ["/profile", "profile", [503, "profile_invalid"], /has a mistake/],
    ["/discover", "jobs", [503, "database_unavailable"], /cannot be read right now/],
    ["/usage", "usage", [500, "internal_error"], /Something went wrong/],
  ] as const)("explains a problem on %s", async (path, name, answer, text) => {
    openApp(path, { [name]: [...answer] });
    const alert = await (await main()).findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(alert).not.toHaveTextContent("For developers");
  });

  it("tries again when the program is back", async () => {
    const app = openApp("/applications", { applications: "offline" });
    const alert = await (await main()).findByRole("alert", undefined, { timeout: 4000 });
    expect(alert).toHaveTextContent("does not answer");
    app.answers.applications = { ...(await import("./data")).applications };
    await app.user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("row", { name: /Python Intern/ })).toBeInTheDocument();
  });
});

describe("command palette", () => {
  it("opens with Ctrl+K and goes to a page", async () => {
    const app = openApp("/");
    await screen.findByRole("heading", { name: /Mira/ });
    await app.user.keyboard("{Control>}k{/Control}");
    await app.user.type(await screen.findByRole("combobox"), "sett{Enter}");
    await waitFor(() => {
      expect(app.address()).toBe("/settings");
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("finds internships and opens them", async () => {
    const app = openApp("/", { jobs: jobPage([job]) });
    await app.user.click(await screen.findByRole("button", { name: "Search or jump to…" }));
    await app.user.type(screen.getByRole("combobox"), "python");
    await app.user.click(await screen.findByRole("option", { name: /Python Intern/ }));
    expect(app.lastQuery("jobs")?.get("q")).toBe("python");
    expect(await screen.findByRole("dialog", { name: /Python Intern/ })).toBeInTheDocument();
  });

  it("changes the language", async () => {
    const app = openApp("/profile");
    await screen.findByRole("heading", { name: "Mira Halden" });
    await app.user.keyboard("{Control>}k{/Control}");
    await app.user.type(await screen.findByRole("combobox"), "turkce{Enter}");
    expect(await screen.findByRole("heading", { level: 1, name: "Profil" })).toBeInTheDocument();
  });
});

describe("texts", () => {
  const empty = {
    overview: emptyOverview,
    jobs: jobPage([]),
    applications: { ...applications, items: [], total: 0, pages: 0, states: {} },
    calendar: emptyCalendar,
    cv: { ...cv, has_details: false, versions: [], letters: [], listings: [] },
    usage: { ...usage, mode: "free", history: [], fallback: null, has_prices: false },
    profile: [404, "profile_missing"] as [number, string],
  };
  const broken = Object.fromEntries(
    PAGES.map(({ name }) => [
      name === "discover" ? "jobs" : name,
      [503, "database_unavailable"] as [number, string],
    ]),
  );
  /** Words of the English pages that are not a name, a product or a word in both languages. */
  const ENGLISH = /\b(the|your|you|is|are|not|yet|found|with|this|here|and|no)\b/i;

  it.each(
    Object.entries({ filled: {}, empty, broken }).flatMap(([kind, answers]) =>
      PATHS.map((path) => [kind, path, answers] as const),
    ),
  )("are all there and Turkish: %s %s", async (_kind, path, answers) => {
    language.set("tr");
    openApp(path, answers);
    const page = await screen.findByRole("main");
    await waitFor(() => {
      expect(within(page).queryByRole("status")).not.toBeInTheDocument();
    });
    const texts = page.innerHTML.replace(/<[^>]*>/g, "\n");
    expect(texts).not.toMatch(/\b[a-z]+\.[a-z][a-zA-Z_]+\b(?!\.yaml)(?<!\.yaml|\.env|\.ics|\.com)/); // a missing key
    const untranslated = texts.split("\n").filter((text) => ENGLISH.test(text));
    expect(untranslated).toEqual([]);
  });
});

it("only ever reads from its own API", async () => {
  const errors = vi.spyOn(console, "error");
  const app = openApp("/");
  await screen.findByRole("heading", { name: /Mira/ });
  for (const { path } of PAGES) {
    await app.user.click(
      within(screen.getByRole("navigation", { name: "Main navigation" }))
        .getAllByRole("link")
        .find((link) => link.getAttribute("href") === path) as HTMLElement,
    );
  }
  expect(new Set(app.requests.map(({ method }) => method))).toEqual(new Set(["GET"]));
  expect(errors).not.toHaveBeenCalled();
});

describe("CV", () => {
  const region = async (name: string) => within(await screen.findByRole("region", { name }));

  it("shows the CV as plain text, without contact details", async () => {
    openApp("/cv");
    const paper = within(await (await main()).findByRole("article"));
    expect(paper.getByRole("heading", { name: "Mira Halden" })).toBeInTheDocument();
    expect(paper.getAllByRole("heading", { level: 4 }).map((one) => one.textContent)).toEqual([
      "Education",
      "Experience",
      "Projects",
      "Skills",
      "Languages",
      "Certificates",
    ]);
    expect(paper.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(paper.getByText("github.com/mira/trailmark")).toBeInTheDocument();
    expect(paper.queryByRole("link")).not.toBeInTheDocument();
    expect((await region("Preview")).getByText(/^1 page\. Your contact details/)).toBeVisible();
  });

  it("says which file goes into drafts, and what a program finds in it", async () => {
    openApp("/cv");
    const file = await region("The file for your drafts");
    expect(file.getByText("Version 2")).toBeInTheDocument();
    expect(file.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
      "Good: The file opens",
      "Problem: Not the same as in your profile: phone number. No draft can be made with it",
      "Can be better: In your profile, but not in the CV: Git",
    ]);
    expect(file.queryByText(/A new version would differ/)).not.toBeInTheDocument();
  });

  it("compares the CV with the chosen listing", async () => {
    const app = openApp("/cv");
    const choice = await screen.findByRole("combobox", { name: "CV for: All listings" });
    app.answers.cv = cvForListing;
    await app.user.click(choice);
    await app.user.click(await screen.findByRole("option", { name: "Python Intern, Quillstack" }));
    const advice = await region("What the listing asks for");
    expect(app.address()).toBe("/cv?for=1");
    expect(app.lastQuery("cv")?.get("listing")).toBe("1");
    expect(advice.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
      "SQLYour CV shows it: Tutor",
      "PostgreSQLYour CV writes Postgres, the listing PostgreSQL. Use the listing’s word too",
      "Java or Kotlin (a plus)Neither in your profile nor in your CV. Add it only if you really know it",
    ]);
    const file = await region("The file for your drafts");
    expect(file.getByText(/no version of its own yet/)).toBeInTheDocument();
    expect(file.getByText(/A new version would differ/)).toBeInTheDocument();
    expect(app.requests.every(({ method }) => method === "GET")).toBe(true);
  });

  it("copies the command that makes the PDF", async () => {
    const app = openApp("/cv?for=1", { cv: cvForListing });
    const command = "internship-agent cv build 1 --open";
    await app.user.click(await screen.findByRole("button", { name: `Copy “${command}”` }));
    expect(await screen.findByText("Copied")).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(command);
  });

  it("shows where a version went, and that a file is gone", async () => {
    openApp("/cv");
    const versions = await region("Versions");
    const [second, first] = versions.getAllByRole("heading", { level: 3 });
    expect(second?.closest("li")).toHaveTextContent(
      "In a draft for 1 companyPython Intern Quillstack",
    );
    expect(second?.closest("li")).toHaveTextContent("Goes with every listing");
    expect(first?.closest("li")).toHaveTextContent(
      "Its file in private/cv is missing or changed, or nobody can verify it.",
    );
    expect(versions.getByText(/“internship-agent cv use 2”/)).toBeInTheDocument();
    const letters = await region("Cover letters");
    expect(letters.getByRole("listitem")).toHaveTextContent("Appliedwith CV version 2");
  });

  it("explains itself at the start, and what a mistake means", async () => {
    const file = { version: null, is_for_listing: false, exists: false, is_up_to_date: null };
    const start = openApp("/cv", {
      cv: { ...cv, has_details: false, file: { ...file, checks: [] }, versions: [], letters: [] },
    });
    for (const text of [/^Only from your profile so far/, "Your own file", "No versions yet"]) {
      expect(await screen.findByText(text)).toBeInTheDocument();
    }
    expect(screen.getByText(/^The file is missing/)).toBeInTheDocument();
    start.unmount();
    const broken = openApp("/cv", { cv: [503, "cv_details_invalid"] });
    expect(await screen.findByText(/^private\/cv\.yaml has a mistake/)).toBeInTheDocument();
    broken.unmount();
    const gone = openApp("/cv?for=99", { cv: [404, "job_not_found"] });
    await gone.user.click(await screen.findByRole("link", { name: "All listings" }));
    expect(gone.address()).toBe("/cv");
  });

  it("ignores an address that is no number", async () => {
    const app = openApp("/cv?for=1%20OR%201");
    await screen.findByRole("article");
    expect(app.lastQuery("cv")?.has("listing")).toBe(false);
  });

  it("is one click away from a listing, which names the version it got", async () => {
    const detail = jobDetail.application_detail;
    if (!detail) throw new Error("the sample changed");
    const app = openApp("/discover?job=1", {
      "jobs/1": { ...jobDetail, application_detail: { ...detail, cv_version: 2 } },
    });
    const panel = within(await screen.findByRole("dialog"));
    expect((await panel.findByText("Version 2")).parentElement).toHaveTextContent(
      "CV in the draftVersion 2",
    );
    await app.user.click(panel.getByRole("link", { name: "Compare with your CV" }));
    expect(app.address()).toBe("/cv?for=1");
  });
});
