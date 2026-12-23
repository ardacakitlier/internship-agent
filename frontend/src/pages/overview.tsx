import { Compass, Search } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Activity, JobSummary, Overview as Data, PlannedInterview } from "@/api/client";
import { useOverview } from "@/api/queries";
import { ChartPanel, DailyBars } from "@/components/chart";
import { FallbackStatus } from "@/components/fallback-status";
import { Page } from "@/components/page";
import { Fact, Facts, Panel } from "@/components/panel";
import { RelativeTime } from "@/components/relative-time";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Skeleton, SkeletonRows } from "@/components/ui/skeleton";
import { Clashes } from "@/job/interview";
import { JobLink } from "@/job/job-link";
import { Score } from "@/job/score";
import { type AnyStatus, JobStatusIcon } from "@/job/status";
import { useFormat } from "@/lib/format";
import { APPLICATION_STATES } from "./application-states";
import { Attention } from "./attention";

const ACTIVITY_ICONS: Record<Exclude<Activity["kind"], "search">, AnyStatus | "answered"> = {
  found: "new",
  offered: "offered",
  skipped: "skipped",
  drafted: "draft",
  cancelled: "cancelled",
  sending: "sending",
  tested: "draft",
  failed: "failed",
  unconfirmed: "unconfirmed",
  sent: "applied",
  manual: "applied",
  answered: "answered",
  interview: "interview",
  job_offer: "job_offer",
  rejection: "rejection",
  waiting: "applied",
  planned: "interview",
  unplanned: "cancelled",
};

/** The API decides what is an open match, here and on the page behind this address. */
const OPEN_MATCHES = "/discover?match=open";

function NextInterview({ interview }: { interview: PlannedInterview }) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <div className="mt-1.5 space-y-1 text-sm">
      <Link
        to={`/calendar?week=${interview.day}`}
        className="inline-flex gap-1.5 underline-offset-4 hover:underline"
      >
        <JobStatusIcon status="interview" className="mt-0.5 size-4" />
        <span className="wrap-anywhere">
          {t("overview.nextInterview", {
            when: `${format.weekDay(interview.day)}, ${interview.start}`,
            title: interview.title,
          })}
        </span>
      </Link>
      <Clashes clashes={interview.clashes} />
    </div>
  );
}

function Greeting({ data }: { data: Data }) {
  const { t } = useTranslation();
  const hour = new Date().getHours();
  const greeting = t(
    hour < 12 ? "overview.morning" : hour < 18 ? "overview.afternoon" : "overview.evening",
  );
  return (
    <div>
      <h2 className="text-2xl font-semibold tracking-tight">
        {data.first_name ? t("overview.greeting", { greeting, name: data.first_name }) : greeting}
      </h2>
      {Object.values(data.attention).every((count) => count === 0) && (
        <p className="mt-1 text-muted">{t("overview.nothingWaits")}</p>
      )}
      {data.next_interview && <NextInterview interview={data.next_interview} />}
    </div>
  );
}

function Figure({
  to,
  name,
  value,
  hint,
}: {
  to: string;
  name: string;
  value: ReactNode;
  hint?: string;
}) {
  return (
    <Link
      to={to}
      className="group block bg-card p-4 transition-colors duration-150 hover:bg-hover focus-visible:-outline-offset-2"
    >
      <span className="block text-sm text-muted">{name}</span>
      <span className="mt-1 block text-2xl font-semibold tracking-tight tabular-nums">{value}</span>
      {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
    </Link>
  );
}

/** Two limits of their own, so neither may look like a part of the other. */
function UsedToday({ ai }: { ai: Data["ai"] }) {
  const { t } = useTranslation();
  const rows = [
    { name: t("usage.assessments"), quota: ai.assessments_today },
    { name: t("usage.letters"), quota: ai.letters_today },
  ];
  return (
    <span className="mt-1 block space-y-1">
      {rows.map(({ name, quota }) => (
        <span
          key={name}
          className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm font-normal tracking-normal text-muted"
        >
          {name}{" "}
          <span className="text-lg font-semibold text-foreground">
            {t("overview.aiUsed", { used: quota.used, limit: quota.limit })}
          </span>
        </span>
      ))}
    </span>
  );
}

/** One panel with four cells: these numbers belong together. */
function Figures({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { discovered, ai } = data;
  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border xl:grid-cols-4">
      <Figure
        to="/discover"
        name={t("overview.discovered")}
        value={format.number(discovered.total)}
        hint={
          discovered.last_7_days === null
            ? t("overview.discoveredUnknown")
            : t("overview.discoveredWeek", { count: discovered.last_7_days })
        }
      />
      <Figure
        to={`${OPEN_MATCHES}&min_score=${data.strong_match_score}`}
        name={t("overview.strong")}
        value={format.number(data.strong_matches)}
        hint={t("overview.strongHint", { score: data.strong_match_score })}
      />
      <Figure
        to="/applications?group=submitted"
        name={t("overview.applied")}
        value={format.number(data.applied)}
        hint={t("overview.appliedWeek", { count: data.applied_last_7_days })}
      />
      <Figure
        to="/usage"
        name={t("overview.ai")}
        {...(ai.mode === "free"
          ? { value: t("usage.modes.free"), hint: t("overview.aiFree") }
          : { value: <UsedToday ai={ai} /> })}
      />
    </div>
  );
}

function JobRows({ jobs, end }: { jobs: JobSummary[]; end: (job: JobSummary) => ReactNode }) {
  const { t } = useTranslation();
  return (
    <ul className="divide-y">
      {jobs.map((job) => (
        <li
          key={job.id}
          className="relative flex items-center gap-3 px-4 py-2.5 transition-colors duration-150 hover:bg-hover"
        >
          <JobStatusIcon status={job.application ?? job.status} />
          <div className="min-w-0 grow">
            <JobLink
              id={job.id}
              title={job.title}
              isRow
              className="block text-sm max-sm:line-clamp-2 sm:truncate"
            />
            <p className="text-sm text-muted sm:truncate">
              {job.company || t("common.noCompany")}
              {job.location && `, ${job.location}`}
            </p>
          </div>
          <div className="shrink-0">{end(job)}</div>
        </li>
      ))}
    </ul>
  );
}

function ViewAll({ to, of }: { to: string; of: string }) {
  const { t } = useTranslation();
  return (
    <Link
      to={to}
      aria-label={`${t("common.viewAll")}: ${of}`}
      className="shrink-0 rounded-sm text-sm text-accent-text underline-offset-4 hover:underline"
    >
      {t("common.viewAll")}
    </Link>
  );
}

function FoundPerDay({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const days = data.discovered.per_day;
  return (
    <ChartPanel
      title={t("overview.perDay")}
      data={days}
      columns={[
        { label: t("overview.listings"), value: (day) => format.number(Number(day.count)) },
      ]}
    >
      {days.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">{t("overview.perDayEmpty")}</p>
      ) : (
        <DailyBars
          data={days}
          height={180}
          series={[{ key: "count", label: t("overview.listings"), color: "var(--chart-1)" }]}
        />
      )}
    </ChartPanel>
  );
}

function Automation({ data }: { data: Data }) {
  const { t } = useTranslation();
  const { last_search: last, ai } = data;
  return (
    <Panel title={t("overview.automation")}>
      <Facts>
        <Fact name={t("overview.lastSearch")}>
          {last ? <RelativeTime at={last.finished_at} /> : t("overview.lastSearchNone")}
          {last && (
            <span className="block font-normal text-muted">
              {t("overview.lastSearchResult", { found: last.found, offered: last.offered })}
            </span>
          )}
          {last && last.failed_sources > 0 && (
            <span className="block font-normal text-warning">
              {t("overview.failedSources", { count: last.failed_sources })}
            </span>
          )}
        </Fact>
        <Fact name={t("overview.schedule")}>
          {t("overview.scheduleValue", { time: data.run_at })}
        </Fact>
        <Fact name={t("overview.assessments")}>
          {t(ai.mode === "free" ? "overview.assessedByRules" : "overview.assessedByAi")}
        </Fact>
      </Facts>
      {ai.fallback && (
        <div className="border-t px-4 py-3">
          <FallbackStatus fallback={ai.fallback} />
        </div>
      )}
    </Panel>
  );
}

function Breakdown({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const states = APPLICATION_STATES.filter((state) => data.applications[state]);
  const most = Math.max(1, ...states.map((state) => data.applications[state] ?? 0));
  return (
    <Panel
      title={t("overview.breakdown")}
      action={<ViewAll to="/applications" of={t("nav.applications")} />}
    >
      {states.length === 0 ? (
        <p className="px-4 py-8 text-center text-sm text-muted">{t("overview.breakdownEmpty")}</p>
      ) : (
        <ul className="py-1.5">
          {states.map((state) => {
            const count = data.applications[state] ?? 0;
            return (
              <li key={state}>
                <Link
                  to={`/applications?state=${state}`}
                  className="grid grid-cols-[10rem_1fr_1.5rem] items-center gap-3 px-4 py-1.5 text-sm transition-colors duration-150 hover:bg-hover focus-visible:-outline-offset-2"
                >
                  <span className="flex items-center gap-2 truncate">
                    <JobStatusIcon status={state} />
                    {t(`status.${state}`)}
                  </span>
                  <span
                    aria-hidden
                    className="h-2 rounded-r-xs bg-chart-1"
                    style={{ width: `${(count / most) * 100}%` }}
                  />
                  <span className="text-right font-mono tabular-nums">{format.number(count)}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

function RecentActivity({ activity }: { activity: Activity[] }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("overview.activity")}>
      {activity.length === 0 ? (
        <p className="px-4 py-8 text-center text-sm text-muted">{t("overview.activityEmpty")}</p>
      ) : (
        <ol className="divide-y">
          {activity.map((item) => (
            <li
              key={`${item.kind} ${item.at} ${item.job_id ?? ""}`}
              className="flex gap-3 px-4 py-2.5 text-sm"
            >
              {item.kind === "search" ? (
                <Search className="mt-0.75 size-3.5 shrink-0 text-muted" aria-hidden />
              ) : (
                <JobStatusIcon status={ACTIVITY_ICONS[item.kind]} className="mt-0.75" />
              )}
              <div className="min-w-0 grow">
                {item.kind === "search" ? (
                  <p>
                    {t("activity.search", { found: item.found ?? 0, offered: item.offered ?? 0 })}
                  </p>
                ) : (
                  <p>{t(`activity.${item.kind}`)}</p>
                )}
                {item.job_id && item.title && (
                  <JobLink id={item.job_id} title={item.title} className="font-normal text-muted" />
                )}
              </div>
              <RelativeTime at={item.at} className="shrink-0 text-xs leading-5 text-muted" />
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

function OverviewSkeleton() {
  return (
    <Loading>
      <Page>
        <div className="space-y-2">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-80 max-w-full" />
        </div>
        <Skeleton className="h-26 w-full rounded-lg" />
        <div className="grid gap-5 lg:grid-cols-3">
          <div className="rounded-lg border bg-card lg:col-span-2">
            <SkeletonRows count={5} />
          </div>
          <Skeleton className="h-64 rounded-lg" />
        </div>
      </Page>
    </Loading>
  );
}

export function Component() {
  const { t } = useTranslation();
  const { data, error, refetch } = useOverview();
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <OverviewSkeleton />;
  return (
    <Page>
      <Greeting data={data} />
      <Attention counts={data.attention} />
      <Figures data={data} />
      <div className="grid items-start gap-5 lg:grid-cols-3">
        <div className="min-w-0 space-y-5 lg:col-span-2">
          {data.discovered.total === 0 ? (
            <div className="rounded-lg border bg-card">
              <EmptyState
                icon={Compass}
                title={t("overview.empty")}
                hint={t("overview.emptyHint")}
              />
            </div>
          ) : (
            <>
              <Panel
                title={t("overview.topMatches")}
                action={<ViewAll to={OPEN_MATCHES} of={t("overview.topMatches")} />}
              >
                {data.top_matches.length === 0 ? (
                  <p className="px-4 py-8 text-center text-sm text-muted">
                    {t("overview.topMatchesEmpty")}
                  </p>
                ) : (
                  <JobRows jobs={data.top_matches} end={(job) => <Score match={job.match} />} />
                )}
              </Panel>
              <FoundPerDay data={data} />
              <Panel
                title={t("overview.recent")}
                action={<ViewAll to="/discover?sort=found" of={t("overview.recent")} />}
              >
                <JobRows
                  jobs={data.recent}
                  end={(job) =>
                    job.found_at && (
                      <RelativeTime at={job.found_at} className="text-xs text-muted" />
                    )
                  }
                />
              </Panel>
            </>
          )}
        </div>
        <div className="min-w-0 space-y-5">
          <Automation data={data} />
          <Breakdown data={data} />
          <RecentActivity activity={data.activity} />
        </div>
      </div>
    </Page>
  );
}
