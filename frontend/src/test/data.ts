import type {
  Analytics,
  ApplicationPage,
  CalendarWeek,
  CommuteView,
  CvView,
  FinishedSearch,
  SearchView,
  SkillsView,
  JobDetail,
  JobPage,
  JobSummary,
  Overview,
  PlannedInterview,
  ProfileView,
  SettingsView,
  Usage,
} from "@/api/client";

export const job: JobSummary = {
  id: 1,
  title: "Python Intern",
  company: "Quillstack",
  location: "Warszawa, Wola",
  workplace: "office",
  office_days: null,
  source: "linkedin alert",
  status: "offered",
  position: "software",
  listing: "listed",
  beginners: null,
  application: "draft",
  match: { score: 87, level: "strong", eligibility: "conditional", assessed_by: "ai" },
  commute: {
    minutes: 25,
    is_exact: true,
    campus_minutes: null,
    points: 0,
    weekly_hours: 2.5,
    is_at_least: true,
  },
  weekly_hours: 20,
  found_at: "2026-12-20T08:00:00Z",
  posted_at: null,
  closes_on: null,
};

/** As little as the API can say about a listing. */
export const unknownJob: JobSummary = {
  ...job,
  id: 2,
  title: "Mystery Trainee",
  company: "",
  location: "",
  status: "new",
  application: null,
  match: null,
  commute: null,
  weekly_hours: null,
  found_at: null,
};

type Requirement = NonNullable<JobDetail["requirements"]>[number];

/** The API writes the text in both languages. */
export function requirement(
  kind: Requirement["kind"],
  state: Requirement["state"],
  text: string,
  quote: string | null = null,
): Requirement {
  return { kind, state, text: { en: text, tr: `${text} (tr)` }, quote, is_optional: false };
}

export const jobDetail: JobDetail = {
  ...job,
  url: "https://example.com/jobs/1",
  is_official: true,
  method: "email",
  chosen_cv: { version: 2, is_for_listing: false },
  description: "First line\n<img src=x onerror=alert(1)>",
  sources: ["linkedin alert", "greenhouse"],
  office_address: "ul. Przykładowa 1",
  season: "term",
  requirements: [
    requirement("time", "met", "20 h fit"),
    requirement("flexible", "info", "Flexible hours"),
    requirement("graduation", "unclear", "Graduation is open", "Graduating in 2028"),
    requirement("language", "met", "English is fine", "English B2 and German B1"),
    requirement("language", "unmet", "German is missing", "English B2 and German B1"),
    { ...requirement("language", "unmet", "French would be a plus"), is_optional: true },
    requirement("commute", "not_stated", "No office address"),
  ],
  skills: [
    { options: ["Python"], is_optional: false, yours: "Python", level: "beginner" },
    { options: ["Java", "Kotlin"], is_optional: false, yours: null, level: null },
    { options: ["Docker"], is_optional: true, yours: null, level: null },
  ],
  score: { skills: 91, commute: 4, minimum: 60, keywords: null },
  reasons_for: ["Python is used daily"],
  reasons_against: ["Needs German"],
  profile_changed: false,
  interview: null,
  application_detail: {
    state: "draft",
    changed_at: "2026-12-21T09:00:00Z",
    attempted_at: null,
    problem: null,
    is_retry_safe: null,
    open_reply: null,
    cv_version: null,
  },
  history: [
    { kind: "found", at: "2026-12-20T08:00:00Z", detail: null },
    { kind: "drafted", at: "2026-12-21T09:00:00Z", detail: null },
  ],
  is_history_complete: true,
};

/** A score that the rules counted: 30 + 23 + 5. */
export const keywords: NonNullable<NonNullable<JobDetail["score"]>["keywords"]> = {
  start: 30,
  skills: [
    {
      options: ["Python"],
      is_optional: false,
      yours: "Python",
      level: "beginner",
      worth: 6,
      most: 10,
    },
    { options: ["SQL"], is_optional: false, yours: "SQL", level: null, worth: 8, most: 10 },
    {
      options: ["Java", "Kotlin"],
      is_optional: false,
      yours: null,
      level: null,
      worth: 0,
      most: 10,
    },
    { options: ["Docker"], is_optional: true, yours: null, level: null, worth: 0, most: 4 },
  ],
  worth: 14,
  asked: 34,
  for_skills: 23,
  most_for_skills: 55,
  interests: ["backend"],
  for_interests: 5,
  most_for_interests: 15,
};

export const unknownDetail: JobDetail = {
  ...unknownJob,
  url: null,
  is_official: false,
  method: "unknown",
  chosen_cv: null,
  description: "",
  sources: ["adzuna"],
  office_address: null,
  season: null,
  requirements: null,
  skills: null,
  score: null,
  reasons_for: [],
  reasons_against: [],
  profile_changed: null,
  application_detail: null,
  interview: null,
  history: [],
  is_history_complete: false,
};

export function jobPage(items: JobSummary[], total = items.length): JobPage {
  return { items, total, page: 1, page_size: 25, pages: Math.ceil(total / 25) };
}

export const finishedSearch: FinishedSearch = {
  id: 7,
  origin: "panel",
  started_at: "2026-12-21T08:00:00Z",
  finished_at: "2026-12-21T08:01:00Z",
  listings: 26,
  new: 4,
  known: 22,
  suitable: 19,
  failed_sources: 2,
  readings: [
    { provider: "greenhouse", name: "Quillstack", listings: 24, problem: null },
    { provider: "lever", name: "Oakthread", listings: 0, problem: null },
    { provider: "workable", name: "Copperpine", listings: 2, problem: "partial" },
    { provider: "adzuna", name: "Adzuna", listings: 0, problem: "settings" },
    { provider: "email alerts", name: "email alerts", listings: 0, problem: null },
  ],
};

/** From a version that did not count everything. */
export const oldSearch: FinishedSearch = {
  id: 6,
  origin: null,
  started_at: null,
  finished_at: "2026-12-20T08:01:00Z",
  listings: null,
  new: 11,
  known: null,
  suitable: null,
  failed_sources: 0,
  readings: null,
};

export const search: SearchView = {
  blocked: null,
  next_at: null,
  sources: 52,
  progress: null,
  history: [finishedSearch, oldSearch],
};

export const runningSearch: SearchView = {
  ...search,
  blocked: "running",
  progress: {
    is_running: true,
    stage: "sources",
    origin: "panel",
    started_at: "2026-12-22T08:00:00Z",
    total: 5,
    readings: finishedSearch.readings?.slice(0, 3) ?? [],
  },
};

export const filterOptions = {
  locations: [{ value: "Warszawa, Wola", count: 3 }],
  positions: [
    { value: "testing", count: 2 },
    { value: "other", count: 1 },
  ],
  statuses: { new: 4, offered: 1, applied: 0, skipped: 2, rejected: 5 },
};

export const interview: PlannedInterview = {
  job_id: 1,
  title: "Python Intern",
  company: "Quillstack",
  day: "2026-12-24",
  start: "11:00",
  end: "12:00",
  place: "https://meet.example.com/abc",
  link: "https://meet.example.com/abc",
  travel_minutes: null,
  leave_at: null,
  google_link: "https://calendar.google.com/calendar/render?action=TEMPLATE",
  clashes: [{ title: "", start: "08:00", end: "12:00" }],
};

const DAYS = ["21", "22", "23", "24", "25", "26", "27"].map(
  (day): CalendarWeek["days"][number] => ({
    day: `2026-12-${day}`,
    is_today: day === "23",
    is_past: day < "23",
    all_day: day === "25" ? ["Databases report due"] : [],
    entries: [],
    free: day === "25" ? [{ start: "08:00", end: "18:00", top: 480, bottom: 1080 }] : [],
    free_hours: day === "25" ? 10 : 0,
  }),
);

const entry: CalendarWeek["days"][number]["entries"][number] = {
  kind: "class",
  title: "",
  start: "08:00",
  end: "12:00",
  place: "",
  link: null,
  is_busy: true,
  job_id: null,
  clashes: [],
  top: 480,
  bottom: 720,
  lane: 0,
  lanes: 2,
};

/** On Thursday an interview clashes with a class that has no name in the profile. */
export const calendar: CalendarWeek = {
  timezone: "Europe/Warsaw",
  first_day: "2026-12-21",
  last_day: "2026-12-27",
  previous_week: "2026-12-14",
  next_week: "2026-12-28",
  is_current: true,
  now: 720,
  from_hour: 8,
  to_hour: 18,
  days: DAYS.map((day) =>
    day.day === interview.day
      ? {
          ...day,
          entries: [
            entry,
            {
              ...entry,
              kind: "interview",
              title: interview.title,
              start: "11:00",
              job_id: 1,
              clashes: interview.clashes,
              top: 660,
              lane: 1,
            },
          ],
        }
      : day,
  ),
  free_hours: 10,
  interviews: [interview],
  without_time: [{ job_id: 2, title: "Mystery Trainee", company: "" }],
  calendars: [
    { name: "timetable", events: 40, saved_at: "2026-12-20T08:00:00Z" },
    { name: null, events: 1, saved_at: "2026-12-23T08:00:00Z" },
  ],
};

export const emptyCalendar: CalendarWeek = {
  ...calendar,
  days: DAYS.map((day) => ({ ...day, all_day: [], free: [], free_hours: 0 })),
  free_hours: 0,
  interviews: [],
  without_time: [],
  calendars: [],
};

const quota = { used: 6, limit: 10, remaining: 4 };

const nothingWaits: Overview["attention"] = {
  offered: 0,
  draft: 0,
  created: 0,
  failed: 0,
  unclear: 0,
  unconfirmed: 0,
  replies: 0,
  without_time: 0,
};

export const overview: Overview = {
  first_name: "Mira",
  discovered: { total: 1234, last_7_days: 24, per_day: [{ day: "2026-12-20", count: 3 }] },
  strong_matches: 8,
  strong_match_score: 80,
  attention: { ...nothingWaits, offered: 2, failed: 1, replies: 1 },
  next_interview: null,
  applied: 9,
  applied_last_7_days: 1,
  applications: {
    offered: 2,
    draft: 0,
    creating: 0,
    created: 0,
    unclear: 0,
    unconfirmed: 0,
    failed: 1,
    applied: 6,
    interview: 1,
    job_offer: 1,
    rejection: 1,
    cancelled: 0,
    skipped: 0,
  },
  top_matches: [job],
  recent: [unknownJob],
  activity: [
    { kind: "search", at: "2026-12-21T08:00:00Z", found: 4, offered: 1 },
    { kind: "sent", at: "2026-12-20T08:00:00Z", job_id: 1, title: "Python Intern" },
  ],
  last_search: { finished_at: "2026-12-21T08:00:00Z", found: 4, offered: 1, failed_sources: 1 },
  run_at: "08:30",
  overdue_since: null,
  ai: {
    mode: "economy",
    assessments_today: quota,
    letters_today: { used: 1, limit: 3, remaining: 2 },
    fallback: { is_on: false, assessments: null, letters: null, problem: null },
  },
};

export const emptyOverview: Overview = {
  ...overview,
  first_name: null,
  discovered: { total: 0, last_7_days: null, per_day: [] },
  strong_matches: 0,
  attention: nothingWaits,
  applied: 0,
  applied_last_7_days: 0,
  applications: {
    offered: 0,
    draft: 0,
    creating: 0,
    created: 0,
    unclear: 0,
    unconfirmed: 0,
    failed: 0,
    applied: 0,
    interview: 0,
    job_offer: 0,
    rejection: 0,
    cancelled: 0,
    skipped: 0,
  },
  top_matches: [],
  recent: [],
  activity: [],
  last_search: null,
  ai: { ...overview.ai, mode: "free", fallback: null },
};

export const applications: ApplicationPage = {
  items: [
    {
      job_id: 1,
      title: "Python Intern",
      company: "Quillstack",
      source: "adzuna",
      state: "applied",
      method: "portal",
      match: job.match,
      changed_at: null,
      open_reply: null,
    },
  ],
  total: 1,
  page: 1,
  page_size: 25,
  pages: 1,
  states: {
    offered: 2,
    draft: 0,
    creating: 0,
    created: 0,
    unclear: 0,
    unconfirmed: 0,
    failed: 0,
    applied: 1,
    interview: 0,
    job_offer: 0,
    rejection: 0,
    cancelled: 0,
    skipped: 0,
  },
};

const totals = {
  assessments: quota,
  letters: { used: 3, limit: 3, remaining: 0 },
  requests: 9,
  failed: 2,
  cache_hits: 5,
  input_tokens: 12345,
  output_tokens: 678,
  cost: { usd: 0.0342, calls_without_price: 1 },
};

const trip = {
  job_id: 1,
  title: "Python Intern",
  company: "Quillstack",
  workplace: "hybrid" as const,
  office_days: 2,
  match: job.match,
  spot: 1,
  commute: {
    minutes: 40,
    is_exact: true,
    campus_minutes: 18,
    points: 2,
    weekly_hours: 2.7,
    is_at_least: false,
  },
};

export const commute: CommuteView = {
  max_minutes: 45,
  knows_campus: true,
  map: {
    width: 4,
    height: 3,
    bands: [
      { up_to: 20, squares: [[1, 1]] },
      { up_to: 30, squares: [] },
      {
        up_to: null,
        squares: [
          [2, 1],
          [3, 2],
        ],
      },
    ],
    river: [
      [0, 0],
      [4, 3],
    ],
    districts: [{ name: "Wola", x: 1, y: 1 }],
  },
  groups: [
    {
      workplace: "remote",
      jobs: 3,
      strong_matches: 2,
      minutes: null,
      weekly_hours: null,
      points: null,
    },
    {
      workplace: "hybrid",
      jobs: 1,
      strong_matches: 1,
      minutes: 40,
      weekly_hours: 2.7,
      points: 2,
    },
    {
      workplace: "office",
      jobs: 0,
      strong_matches: 0,
      minutes: null,
      weekly_hours: null,
      points: null,
    },
  ],
  trips: [
    trip,
    {
      ...trip,
      job_id: 2,
      title: "Mystery Trainee",
      company: "",
      workplace: "office",
      office_days: null,
      spot: null,
      commute: { ...trip.commute, campus_minutes: null, points: 0, weekly_hours: null },
    },
  ],
  spots: [{ number: 1, x: 2.5, y: 1.5 }],
  without_address: 1,
  outdated: 0,
};

export const usage: Usage = {
  mode: "economy",
  assess_model: "claude-haiku-5-5",
  letter_model: "claude-opus-5-6",
  timezone: "Europe/Warsaw",
  has_prices: true,
  today: totals,
  month: { ...totals, cost: { usd: 1.5, calls_without_price: 0 } },
  fallback: { is_on: true, assessments: null, letters: "day", problem: "connection" },
  history: [
    {
      day: "2026-12-21",
      assessments: 6,
      letters: 3,
      cache_hits: 5,
      input_tokens: 12345,
      output_tokens: 678,
      cost: { usd: 0.0342, calls_without_price: 0 },
    },
  ],
};

export const profile: ProfileView = {
  name: "Mira Halden",
  education: {
    university: "Northbridge University",
    degree: "Computer Engineering",
    year: 3,
    graduation: "2028",
  },
  skills: ["Python", "SQL"],
  skill_levels: { Python: "beginner" },
  interests: [],
  languages: [{ code: "pl", level: "B1" }],
  availability: {
    work_start: "08:00",
    work_end: "18:00",
    weekly_hours: 8,
    shortest_shift_hours: 4,
    longest_shift_hours: 8,
    has_imported_classes: false,
    days: [
      { day: "mon", busy: [], free_hours: 10, counted_hours: 8 },
      {
        day: "tue",
        busy: [{ start: "09:00", end: "17:00", label: "labs" }],
        free_hours: 1,
        counted_hours: 0,
      },
    ],
  },
  commute: { max_minutes: 45, accepts_remote: true },
  min_score: 60,
  max_offers_per_day: 5,
  has_cv: false,
};

export const settings: SettingsView = {
  run_at: "08:30",
  creates_gmail_drafts: false,
  ai: {
    mode: "economy",
    assess_model: "claude-haiku-5-5",
    letter_model: "claude-opus-5-6",
    assessments: { per_day: 10, per_month: 200 },
    letters: { per_day: 3, per_month: 60 },
    timezone: "Europe/Warsaw",
  },
  integrations: [
    { name: "claude", state: "configured", last_use: null },
    { name: "gmail", state: "incomplete", last_use: null },
    { name: "adzuna", state: "not_configured", last_use: null },
  ],
  version: "0.3.0",
  is_demo: false,
};

export const skills: SkillsView = {
  jobs: 5,
  without_skills: 1,
  nothing_missing: 2,
  wanted: [
    wanted("Python", "language", "Python", [1, 2, 3], []),
    wanted("Docker", "infrastructure", null, [1], [2]),
    wanted("JavaScript", "language", "TypeScript", [], [3]),
  ],
  learn: [
    {
      name: "Docker",
      kind: "infrastructure",
      missing_in: 1,
      optional_in: 1,
      completes: [1],
      alternatives: ["Podman"],
      builds_on: ["Linux"],
      project: "Trailmark",
    },
  ],
  not_asked_for: ["Fusion 360"],
  listings: [
    { job_id: 1, title: "Python Intern", company: "Quillstack" },
    { job_id: 2, title: "Data Intern", company: "" },
    { job_id: 3, title: "Web Intern", company: "Lumenleaf" },
  ],
};

function wanted(
  name: string,
  kind: SkillsView["wanted"][number]["kind"],
  yours: string | null,
  required: number[],
  optional: number[],
): SkillsView["wanted"][number] {
  const jobs = required.length + optional.length;
  return { name, kind, yours, jobs, required_in: required, optional_in: optional };
}

const here = { job_id: 1, title: "Python Intern", company: "Quillstack" };
const noEntry = { place: "", when: "", address: "", text: "", points: [], skills: [] };

export const cv: CvView = {
  listing: null,
  has_details: true,
  preview: {
    name: "Mira Halden",
    title: "Backend student",
    contact: ["email", "phone", "github"],
    summary: "Likes small tools.",
    education: { ...noEntry, title: "Computer Engineering", place: "Northbridge", when: "2028" },
    experience: [
      { ...noEntry, title: "Tutor", place: "School", when: "2025", points: ["Taught SQL"] },
    ],
    projects: [
      {
        ...noEntry,
        title: "Trailmark",
        address: "github.com/mira/trailmark",
        text: "<img src=x onerror=alert(1)>",
        skills: ["Docker"],
      },
    ],
    skills: ["Python", "SQL"],
    languages: ["English (C1)"],
    certificates: ["English C1"],
    consent: "",
    pages: 1,
    left_out: [],
    unprintable: "",
  },
  file: {
    version: 2,
    is_for_listing: false,
    exists: true,
    is_up_to_date: true,
    checks: [
      { name: "opens", state: "good", found: [] },
      { name: "contact", state: "problem", found: ["phone"] },
      { name: "skills", state: "warning", found: ["Git"] },
    ],
  },
  advice: null,
  versions: [
    {
      number: 2,
      kind: "studio",
      saved_at: "2026-12-20T10:00:00Z",
      pages: 1,
      listing: null,
      is_in_use: true,
      exists: true,
      sent_to: [here],
    },
    {
      number: 1,
      kind: "own",
      saved_at: "2026-12-01T10:00:00Z",
      pages: null,
      listing: null,
      is_in_use: false,
      exists: false,
      sent_to: [],
    },
  ],
  letters: [{ listing: here, state: "applied", changed_at: "2026-12-21T10:00:00Z", cv_version: 2 }],
  listings: [here, { job_id: 2, title: "Mystery Trainee", company: "" }],
};

const need = { is_optional: false, yours: null, listing_word: null, where: [] };

export const cvForListing: CvView = {
  ...cv,
  listing: here,
  file: { ...cv.file, is_up_to_date: false },
  advice: [
    { ...need, kind: "shown", options: ["SQL"], yours: "SQL", where: ["Tutor"] },
    {
      ...need,
      kind: "other_word",
      options: ["PostgreSQL"],
      yours: "Postgres",
      listing_word: "PostgreSQL",
    },
    { ...need, kind: "missing", options: ["Java", "Kotlin"], is_optional: true },
  ],
};

const nothing = { usd: 0, calls_without_price: 0 };
const group = { listings: 1, suggested: 1, applied: 0, answered: 0, interviews: 0 };

export const analytics: Analytics = {
  first_day: "2026-11-30",
  course: [
    { step: "found", count: 40, base: null, base_count: null, percent: null },
    { step: "suggested", count: 24, base: "found", base_count: 40, percent: 60 },
    { step: "letter", count: 14, base: "suggested", base_count: 24, percent: 58 },
    { step: "applied", count: 12, base: "suggested", base_count: 24, percent: 50 },
    { step: "answered", count: 6, base: "applied", base_count: 12, percent: 50 },
    { step: "interview", count: 3, base: "applied", base_count: 12, percent: 25 },
    { step: "job_offer", count: 0, base: "applied", base_count: 12, percent: 0 },
  ],
  answers: {
    median_days: 5.5,
    fastest_days: 1,
    slowest_days: 12,
    to_read: 2,
    waiting: 1,
    patience_days: 14,
    overdue: [
      { job_id: 1, title: "Python Intern", company: "Amberline", days: 30 },
      ...[2, 3, 4, 5].map((job_id) => ({
        job_id,
        title: `Trainee ${job_id}`,
        company: "",
        days: 20,
      })),
    ],
  },
  companies: [
    {
      ...group,
      name: "Amberline",
      search: "amberline",
      listings: 3,
      applied: 2,
      answered: 1,
      interviews: 1,
    },
    ...["B&B", "C", "D", "E", "F", "G", "H", "I"].map((name) => ({
      ...group,
      name,
      search: name.toLowerCase(),
    })),
  ],
  without_company: 1,
  positions: [{ ...group, name: "backend", listings: 5 }],
  sources: [{ ...group, name: "linkedin.com alert", listings: 4 }],
  weeks: [
    {
      first_day: "2026-12-14",
      last_day: "2026-12-20",
      found: 4,
      suggested: 3,
      applied: 2,
      answered: 1,
      ai_requests: 8,
      ai_cost: { usd: 0.25, calls_without_price: 1 },
    },
    {
      first_day: "2026-12-21",
      last_day: "2026-12-23",
      found: 1,
      suggested: 1,
      applied: 0,
      answered: 0,
      ai_requests: 0,
      ai_cost: nothing,
    },
  ],
  months: [],
  ai: {
    has_prices: true,
    requests: 20,
    cost: { usd: 1.2, calls_without_price: 2 },
    usd_per_application: 0.1,
    operations: [
      {
        operation: "assessment",
        count: 12,
        cost: { usd: 0.2, calls_without_price: 2 },
        usd_each: 0.02,
      },
      {
        operation: "letter",
        count: 8,
        cost: { usd: 1, calls_without_price: 0 },
        usd_each: 0.125,
      },
      { operation: "revision", count: 0, cost: nothing, usd_each: null },
    ],
  },
};
