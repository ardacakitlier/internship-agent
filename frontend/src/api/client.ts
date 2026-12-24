import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type Analytics = Schemas["Analytics"];
export type ApplicationPage = Schemas["ApplicationPage"];
export type ApplicationDetail = Schemas["ApplicationDetail"];
export type ApplicationState = NonNullable<Schemas["JobSummary"]["application"]>;
export type ApplicationSummary = Schemas["ApplicationSummary"];
export type Activity = Schemas["Activity"];
export type CalendarWeek = Schemas["CalendarWeek"];
export type CommuteView = Schemas["CommuteView"];
export type Commute = Schemas["Commute"];
export type SkillsView = Schemas["SkillsView"];
export type CvView = Schemas["CvView"];
export type Fallback = Schemas["Fallback"];
export type JobDetail = Schemas["JobDetail"];
export type JobPage = Schemas["JobPage"];
export type JobStatus = Schemas["JobSummary"]["status"];
export type JobSummary = Schemas["JobSummary"];
export type Match = Schemas["Match"];
export type Overview = Schemas["Overview"];
export type PlannedInterview = Schemas["PlannedInterview"];
export type ProfileView = Schemas["ProfileView"];
export type Quota = Schemas["Quota"];
export type SettingsView = Schemas["SettingsView"];
export type Usage = Schemas["Usage"];

/** The calendar file is a plain link for the browser, and all other answers are JSON. */
type Path = Exclude<keyof paths, "/api/v1/calendar/interviews.ics">;
type Answer<P extends Path> = paths[P]["get"]["responses"][200]["content"]["application/json"];
type QueryOf<P extends Path> = paths[P]["get"]["parameters"] extends { query?: infer Q }
  ? Exclude<Q, undefined>
  : never;

/** `code` is a name from the API, or 'offline' when the program does not answer. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly status: number,
  ) {
    super(code);
  }
}

/** A new student has none until `internship-agent setup`. That is a start, not a fault. */
export function isProfileMissing(error: Error | null): boolean {
  return error instanceof ApiError && error.code === "profile_missing";
}

type QueryValue = string | number | boolean | null | undefined;

function toAddress(path: string, query: Record<string, QueryValue | QueryValue[]>): string {
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(query)) {
    for (const item of [value].flat()) {
      if (item !== undefined && item !== null && item !== "") search.append(name, String(item));
    }
  }
  const text = search.toString();
  return text ? `${path}?${text}` : path;
}

function codeOf(body: unknown): string {
  const error = (body as { error?: { code?: unknown } } | null)?.error;
  return typeof error?.code === "string" ? error.code : "unknown";
}

/** Only ever reads. The API has no other method. */
export async function get<P extends Path>(
  path: P,
  options: { query?: QueryOf<P>; id?: number; signal?: AbortSignal } = {},
): Promise<Answer<P>> {
  const address = path.replace("{job_id}", String(options.id));
  let response: Response;
  try {
    response = await fetch(toAddress(address, options.query ?? {}), {
      headers: { Accept: "application/json" },
      signal: options.signal ?? null,
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError("offline", 0);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(codeOf(body), response.status);
  return body as Answer<P>;
}
