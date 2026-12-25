import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createBrowserRouter, RouterProvider } from "react-router";
import { onTestFinished, vi } from "vitest";
import { createQueryClient } from "@/api/queries";
import "@/i18n";
import { Providers } from "@/providers";
import { routes } from "@/routes";
import * as data from "./data";

/** `[status, code]` for a problem, `"offline"` when nobody answers, "wait" for no answer yet. */
type Answer = object | [number, string] | "offline" | "wait";

const ANSWERS: Record<string, Answer> = {
  health: { status: "ok", is_demo: false, version: "0.3.0", has_database: true },
  overview: data.overview,
  jobs: data.jobPage([data.job, data.unknownJob]),
  "jobs/filters": data.filterOptions,
  "jobs/1": data.jobDetail,
  "jobs/2": data.unknownDetail,
  search: data.search,
  "POST search": { has_started: true },
  applications: data.applications,
  calendar: data.calendar,
  commute: data.commute,
  skills: data.skills,
  cv: data.cv,
  analytics: data.analytics,
  usage: data.usage,
  profile: data.profile,
  settings: data.settings,
};

/** The whole app at one address, with an API that only exists here. */
export function openApp(address: string, changed: Record<string, Answer> = {}) {
  const answers = { ...ANSWERS, ...changed };
  const requests: { path: string; query: URLSearchParams; method: string; headers: Headers }[] = [];

  vi.stubGlobal("fetch", (input: string, init?: RequestInit) => {
    const url = new URL(input, "http://127.0.0.1");
    const path = url.pathname.replace("/api/v1/", "");
    const method = init?.method ?? "GET";
    requests.push({ path, query: url.searchParams, method, headers: new Headers(init?.headers) });
    const answer = answers[method === "GET" ? path : `${method} ${path}`] ?? [404, "not_found"];
    if (answer === "wait") return new Promise(() => {});
    if (answer === "offline") return Promise.reject(new TypeError("Failed to fetch"));
    if (Array.isArray(answer)) {
      const [status, code] = answer as [number, string];
      const body = { error: { code, message: "For developers" } };
      return Promise.resolve(Response.json(body, { status }));
    }
    return Promise.resolve(Response.json(answer));
  });

  window.history.replaceState(null, "", address);
  const router = createBrowserRouter(routes);
  onTestFinished(() => {
    router.dispose();
  });
  const view = render(
    <Providers client={createQueryClient()}>
      <RouterProvider router={router} />
    </Providers>,
  );
  return {
    ...view,
    user: userEvent.setup(),
    answers,
    requests,
    /** The newest request to this path. */
    lastQuery: (path: string) => requests.filter((one) => one.path === path).at(-1)?.query,
    address: () => router.state.location.pathname + router.state.location.search,
    title: () => screen.getByRole("heading", { level: 1 }).textContent,
  };
}
