import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PAGES } from "@/layout/navigation";
import { openApp } from "./app";
import { emptyOverview, jobDetail, jobPage, job, overview, settings, usage } from "./data";
import { setScreen } from "./screen";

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
      expect(document.title).toBe(`${app.title()} – InternOS`);
    }
  });

  it("explains an unknown address", async () => {
    const app = openApp("/calendar");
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

describe("overview", () => {
  it("shows the numbers of the API", async () => {
    openApp("/");
    expect(await screen.findByText("1,234")).toBeInTheDocument();
    expect(screen.getByText("24 in the last 7 days")).toBeInTheDocument();
    expect(screen.getByText("2 internships wait for your answer in Telegram.")).toBeInTheDocument();
    expect(screen.getByText("of 10, and 1 of 3 letters")).toBeInTheDocument();
    expect(screen.getByText("Every day at 08:30, while the agent runs")).toBeInTheDocument();
    expect(screen.getByText("1 source could not be read completely")).toBeInTheDocument();
    expect(screen.getByText("Application sent")).toBeInTheDocument();
  });

  it("invites to start when there is nothing yet, without made-up numbers", async () => {
    openApp("/", { overview: emptyOverview });
    expect(await screen.findByText("No internships yet")).toBeInTheDocument();
    expect(screen.getByText("Nothing waits for your answer.")).toBeInTheDocument();
    expect(screen.getByText("Weekly numbers start after 7 recorded days")).toBeInTheDocument();
    expect(screen.getByText("None recorded yet")).toBeInTheDocument();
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
    expect(within(known).getByText("87")).toBeInTheDocument();
    expect(within(known).getByText("Draft")).toBeInTheDocument();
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
      remote: "true",
      min_score: "70",
      sort: "company",
      order: "asc",
      page: "2",
    });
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
    await app.user.click(screen.getByRole("button", { name: /^Open matches/ }));
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.has("open_match")).toBe(false);
    });
    expect(app.address()).toBe("/discover?min_score=80&work=remote&q=data");
    expect(screen.queryByRole("button", { name: /^Open matches/ })).not.toBeInTheDocument();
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
    await app.user.click(await screen.findByRole("menuitemcheckbox", { name: /Offered/ }));
    await waitFor(() => {
      expect(app.lastQuery("jobs")?.get("status")).toBe("offered");
    });
    expect(screen.getByRole("menuitemcheckbox", { name: /Offered/ })).toBeChecked();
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
  it("opens from the list, keeps the filters, and closes with Escape", async () => {
    const app = openApp("/discover?q=python");
    await app.user.click(await screen.findByRole("link", { name: "Python Intern" }));
    expect(app.address()).toBe("/discover?q=python&job=1");
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getByText("20 h needed, 24 h free")).toBeInTheDocument();
    expect(panel.getByText("25 min, your limit is 45")).toBeInTheDocument();
    expect(panel.getByText("English B2, you have C1")).toBeInTheDocument();
    expect(panel.getByText("German B1, not in your profile")).toBeInTheDocument();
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

  it("shows a stranger's description as text, and opens the listing safely", async () => {
    openApp("/?job=1");
    const panel = await screen.findByRole("dialog", { name: /Python Intern/ });
    expect(within(panel).getByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument();
    expect(panel.querySelector("img")).toBeNull();
    const link = within(panel).getByRole("link", { name: /Open original listing/ });
    expect(link).toHaveAttribute("href", "https://example.com/jobs/1");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("separates unknown from known", async () => {
    openApp("/discover?job=2");
    const panel = within(await screen.findByRole("dialog", { name: /Mystery Trainee/ }));
    expect(panel.getByText("The agent has not assessed this listing yet.")).toBeInTheDocument();
    expect(panel.getByText("This listing has no safe web link.")).toBeInTheDocument();
    expect(panel.queryByRole("link")).not.toBeInTheDocument();
    expect(panel.getByText("The source gave no description.")).toBeInTheDocument();
    expect(panel.getAllByText("Not stated").length).toBeGreaterThan(2);
  });

  it("copes with an assistant that says the same thing twice", async () => {
    const complaints = vi.spyOn(console, "error").mockImplementation(() => {});
    const german = { code: "de", level: "B1", yours: null, is_met: false };
    openApp("/?job=1", {
      "jobs/1": { ...jobDetail, languages: [german, german], reasons_against: ["Far", "Far"] },
    });
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    expect(panel.getAllByText("Far")).toHaveLength(2);
    expect(panel.getAllByText("German B1, not in your profile")).toHaveLength(2);
    expect(complaints).not.toHaveBeenCalled();
  });

  it("has no control that sends or changes anything", async () => {
    openApp("/applications?job=1");
    const panel = within(await screen.findByRole("dialog", { name: /Python Intern/ }));
    const names = panel.getAllByRole("button").map((button) => button.getAttribute("aria-label"));
    expect(names).toEqual(["Close"]);
    expect(panel.getByText(/InternOS only reads/)).toBeInTheDocument();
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
    expect(within(row).getByText("Form on the site")).toBeInTheDocument();
    expect(within(row).getByText("Not recorded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "All 3" })).toHaveAttribute("aria-pressed", "true");
    await app.user.click(screen.getByRole("button", { name: "Offered 2" }));
    await waitFor(() => {
      expect(app.lastQuery("applications")?.getAll("state")).toEqual(["offered"]);
    });
  });
});

describe("AI usage", () => {
  it("shows limits, tokens and an estimate that is not called a bill", async () => {
    openApp("/usage");
    expect((await screen.findAllByText("4 left")).length).toBe(2);
    expect(screen.getAllByText("12,345")).toHaveLength(2);
    expect(screen.getByText("≈ $0.034")).toBeInTheDocument();
    expect(screen.getByText("1 request without a price is not included")).toBeInTheDocument();
    expect(screen.getByText(/not a bill/)).toBeInTheDocument();
    expect(screen.getByText(/Today's letters are used up/)).toBeInTheDocument();
    expect(screen.getByText("The last AI request failed: no connection")).toBeInTheDocument();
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

describe("profile and settings", () => {
  it("draws the week from the API's own numbers", async () => {
    openApp("/profile");
    expect(await screen.findByText("8 h free for work")).toBeInTheDocument();
    expect(screen.getByText("10 h free")).toBeInTheDocument();
    expect(screen.getByText("Too short")).toBeInTheDocument();
    expect(screen.getByText("labs, 09:00–17:00")).toBeInTheDocument();
    expect(screen.getByText("File not found")).toBeInTheDocument();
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
    expect(await (await main()).findByText("Configured")).toBeInTheDocument();
    expect(screen.getByText("Incomplete")).toBeInTheDocument();
    expect(screen.getByText("Test mode: saved as files, never sent")).toBeInTheDocument();
    expect(screen.getByText("10 a day, 200 a month")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /API documentation/ })).toHaveAttribute(
      "href",
      "/api-docs/index.html",
    );
  });

  it("marks the demo clearly", async () => {
    openApp("/settings", {
      health: { status: "ok", is_demo: true, version: "0.3.0", has_database: true },
    });
    expect(await screen.findByRole("button", { name: /Demo.*made up/ })).toBeInTheDocument();
  });
});

describe("loading and errors", () => {
  it.each(["/", "/discover", "/applications", "/usage", "/profile", "/settings"])(
    "says that %s is loading",
    async (path) => {
      const name = path === "/" ? "overview" : path.slice(1).replace("discover", "jobs");
      openApp(path, { [name]: "wait" });
      expect(await (await main()).findByRole("status")).toHaveTextContent("Loading");
    },
  );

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
