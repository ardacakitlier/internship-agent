import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Download,
  TriangleAlert,
} from "lucide-react";
import type { CSSProperties } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { type CalendarWeek, isProfileMissing } from "@/api/client";
import { useCalendar } from "@/api/queries";
import { Page } from "@/components/page";
import { Panel } from "@/components/panel";
import { RelativeTime } from "@/components/relative-time";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Clashes, InterviewFacts, useClashes } from "@/job/interview";
import { JobLink } from "@/job/job-link";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { useIsWide } from "@/lib/use-media-query";

type Day = CalendarWeek["days"][number];
type Entry = Day["entries"][number];

const HOUR = 44; // pixels
const KINDS = ["class", "event", "interview"] as const;

const LOOKS: Record<Entry["kind"], string> = {
  class: "bg-selected",
  event: "border-l-3 border-chart-2 bg-chart-2/15",
  interview: "bg-accent text-on-accent",
};

function Weeks({ week }: { week: CalendarWeek }) {
  const { t } = useTranslation();
  return (
    <nav aria-label={t("calendar.weeks")} className="flex gap-1.5">
      <Button size="icon" asChild>
        <Link to={`?week=${week.previous_week}`} aria-label={t("calendar.previousWeek")}>
          <ChevronLeft aria-hidden />
        </Link>
      </Button>
      <Button asChild>
        <Link to="?" aria-current={week.is_current ? "date" : undefined}>
          {t("calendar.thisWeek")}
        </Link>
      </Button>
      <Button size="icon" asChild>
        <Link to={`?week=${week.next_week}`} aria-label={t("calendar.nextWeek")}>
          <ChevronRight aria-hidden />
        </Link>
      </Button>
    </nav>
  );
}

function Interviews({ week }: { week: CalendarWeek }) {
  const { t } = useTranslation();
  const { interviews, without_time: open } = week;
  return (
    <Panel
      title={t("calendar.interviews")}
      hint={t("calendar.interviewsHint")}
      action={
        interviews.length > 0 && (
          <Button asChild>
            <a href="/api/v1/calendar/interviews.ics" download>
              <Download aria-hidden />
              {t("calendar.download")}
            </a>
          </Button>
        )
      }
    >
      {interviews.length + open.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">{t("calendar.noInterviews")}</p>
      ) : (
        <ul className="flex flex-wrap gap-px bg-border">
          {interviews.map((interview) => (
            <li key={interview.job_id} className="min-w-0 grow basis-72 bg-card p-4">
              <JobLink id={interview.job_id} title={interview.title} />
              <p className="mb-2 text-sm text-muted wrap-anywhere">
                {interview.company || t("common.noCompany")}
              </p>
              <InterviewFacts interview={interview} />
            </li>
          ))}
          {open.map((job) => (
            <li key={job.job_id} className="min-w-0 grow basis-72 bg-card p-4">
              <JobLink id={job.job_id} title={job.title} />
              <p className="mb-2 text-sm text-muted wrap-anywhere">
                {job.company || t("common.noCompany")}
              </p>
              <p className="flex gap-1.5 text-sm">
                <Clock3 className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
                <span>
                  <span className="block font-medium">{t("calendar.noTime")}</span>
                  <span className="text-muted">{t("calendar.noTimeHint")}</span>
                </span>
              </p>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

const LINE = 16; // pixels

function Block({ entry, height, style }: { entry: Entry; height: number; style: CSSProperties }) {
  const { t } = useTranslation();
  const describe = useClashes();
  const { start, end, place, kind, clashes, job_id: jobId } = entry;
  const title = entry.title || t(`calendar.kind.${kind}`);
  // Next to something else, or in half an hour, the name needs the room more than the end.
  const hasRoom = entry.lanes === 1 && height > 2.5 * LINE;
  return (
    <li
      title={[`${start}–${end}`, title, place].filter(Boolean).join("\n")}
      className={cn(
        "absolute overflow-hidden rounded-sm px-1.5 py-0.5 text-xs",
        LOOKS[kind],
        !entry.is_busy && "border border-dashed border-border-strong bg-card",
      )}
      style={{ ...style, height }}
    >
      <div
        className="line-clamp-1 wrap-anywhere"
        style={{ WebkitLineClamp: Math.max(1, Math.floor((height - 4) / LINE)) }}
      >
        <span className="sr-only">{t(`calendar.kind.${kind}`)}: </span>
        {clashes.length > 0 && <TriangleAlert className="mr-1 mb-0.5 inline size-3" aria-hidden />}
        <span className={cn("tabular-nums", hasRoom && "block")}>
          {start}
          <span className={cn(!hasRoom && "sr-only")}>–{end}</span>{" "}
        </span>
        {jobId === null ? (
          title
        ) : (
          <JobLink
            id={jobId}
            title={title}
            isRow
            className="focus-visible:after:outline-on-accent"
          />
        )}
        {clashes.length > 0 && <span className="sr-only"> {describe(clashes)}</span>}
      </div>
    </li>
  );
}

/** The API says where everything stands, also side by side. Here minutes only become pixels. */
function Column({ day, week }: { day: Day; week: CalendarWeek }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { from_hour: from, to_hour: to, now } = week;
  const y = (minutes: number) => ((minutes - from * 60) / 60) * HOUR;
  return (
    <section
      aria-label={format.longDay(day.day)}
      className={cn("relative min-w-0 border-l", day.is_past && "bg-background text-muted")}
      style={{
        height: (to - from) * HOUR,
        backgroundImage: "linear-gradient(var(--border) 1px, transparent 1px)",
        backgroundSize: `100% ${HOUR}px`,
      }}
    >
      {day.free.map((time) => (
        <div
          key={time.top}
          className="absolute inset-x-0 bg-accent/10"
          style={{ top: y(time.top), height: y(time.bottom) - y(time.top) }}
        >
          <span className="sr-only">
            {t("calendar.freeTime", { start: time.start, end: time.end })}
          </span>
        </div>
      ))}
      <ol>
        {day.entries.map((entry, index) => (
          <Block
            key={index}
            entry={entry}
            height={y(entry.bottom) - y(entry.top) - 2}
            style={{
              top: y(entry.top) + 1,
              left: `calc(${(entry.lane / entry.lanes) * 100}% + 2px)`,
              width: `calc(${100 / entry.lanes}% - 4px)`,
            }}
          />
        ))}
      </ol>
      {day.is_today && now >= from * 60 && now <= to * 60 && (
        <div aria-hidden className="absolute inset-x-0 h-0.5 bg-error" style={{ top: y(now) }} />
      )}
    </section>
  );
}

const COLUMNS = "grid grid-cols-[3rem_repeat(7,minmax(0,1fr))]";

function Grid({ week }: { week: CalendarWeek }) {
  const { t } = useTranslation();
  const format = useFormat();
  const hours = Array.from(
    { length: week.to_hour - week.from_hour },
    (_, index) => week.from_hour + index,
  );
  const hasWholeDays = week.days.some((day) => day.all_day.length > 0);
  return (
    <div>
      <div className={cn(COLUMNS, "border-b")}>
        <span />
        {week.days.map((day) => (
          <div key={day.day} className="min-w-0 border-l px-2 py-2 text-sm">
            <span
              className={cn(
                "font-medium",
                day.is_today && "rounded-sm bg-accent px-1.5 py-0.5 text-on-accent",
              )}
            >
              {format.weekDay(day.day)}
            </span>
            <span className="mt-1 block text-xs text-muted">
              {day.free_hours > 0 ? t("calendar.freeHours", { hours: day.free_hours }) : "\u00A0"}
            </span>
          </div>
        ))}
      </div>
      {hasWholeDays && (
        <div className={cn(COLUMNS, "border-b text-xs")}>
          <span className="px-2 py-1.5 text-muted">{t("calendar.allDay")}</span>
          {week.days.map((day) => (
            <ul key={day.day} className="min-w-0 space-y-0.5 border-l p-1">
              {day.all_day.map((title, index) => (
                <li
                  key={index}
                  title={title}
                  className="truncate rounded-sm border-l-3 border-chart-2 bg-chart-2/15 px-1.5 py-0.5"
                >
                  {title}
                </li>
              ))}
            </ul>
          ))}
        </div>
      )}
      <div className={COLUMNS}>
        <div aria-hidden className="relative text-right text-xs text-muted tabular-nums">
          {hours.map((hour, index) => (
            <span
              key={hour}
              className={cn("absolute right-2", index > 0 && "-translate-y-1/2")}
              style={{ top: index * HOUR }}
            >
              {hour}:00
            </span>
          ))}
        </div>
        {week.days.map((day) => (
          <Column key={day.day} day={day} week={week} />
        ))}
      </div>
    </div>
  );
}

/** Seven columns do not fit on a phone, so there the week is a list. */
function Agenda({ week }: { week: CalendarWeek }) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <ol className="divide-y">
      {week.days.map((day) => (
        <li key={day.day} className={cn("px-4 py-3", day.is_past && "text-muted")}>
          <h3 className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm font-medium">
            <span className={cn(day.is_today && "text-accent-text")}>
              {format.weekDay(day.day)}
              {day.is_today && `, ${t("calendar.today")}`}
            </span>
            {day.free_hours > 0 && (
              <span className="font-normal text-muted">
                {t("calendar.freeHours", { hours: day.free_hours })}
              </span>
            )}
          </h3>
          {day.entries.length + day.all_day.length === 0 && (
            <p className="mt-1 text-sm text-muted">{t("calendar.nothing")}</p>
          )}
          <ul className="mt-1.5 space-y-1.5 text-sm">
            {day.all_day.map((title, index) => (
              <li key={index} className="grid grid-cols-[5.5rem_1fr] gap-x-2">
                <span className="text-muted">{t("calendar.allDay")}</span>
                <span className="wrap-anywhere">{title}</span>
              </li>
            ))}
            {day.entries.map((entry, index) => (
              <li key={index} className="grid grid-cols-[5.5rem_1fr] gap-x-2">
                <span className="text-muted tabular-nums">
                  {entry.start}–{entry.end}
                </span>
                <div className="min-w-0 wrap-anywhere">
                  <span className="flex items-baseline gap-2">
                    <Swatch kind={entry.kind} />
                    {entry.job_id === null ? (
                      entry.title || t(`calendar.kind.${entry.kind}`)
                    ) : (
                      <JobLink id={entry.job_id} title={entry.title} />
                    )}
                  </span>
                  <Clashes clashes={entry.clashes} className="mt-0.5" />
                </div>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

function Swatch({ kind }: { kind: Entry["kind"] | "free" }) {
  const look = kind === "free" ? "bg-accent/20" : LOOKS[kind];
  return <span aria-hidden className={cn("inline-block size-2.5 shrink-0 rounded-xs", look)} />;
}

function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 border-t px-4 py-2.5 text-sm text-muted">
      {[...KINDS, "free" as const].map((kind) => (
        <li key={kind} className="flex items-center gap-2">
          <Swatch kind={kind} />
          {t(`calendar.kind.${kind}`)}
        </li>
      ))}
    </ul>
  );
}

function Calendars({ calendars }: { calendars: CalendarWeek["calendars"] }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("calendar.imported")} hint={t("calendar.importedHint")}>
      {calendars.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">{t("calendar.noneImported")}</p>
      ) : (
        <ul className="divide-y">
          {calendars.map(({ name, events, saved_at: at }) => (
            <li
              key={name ?? ""}
              className="flex flex-wrap items-baseline justify-between gap-x-6 px-4 py-2.5 text-sm"
            >
              <span className="font-medium wrap-anywhere">{name ?? t("calendar.linked")}</span>
              <span className="text-muted">
                {t("calendar.events", { count: events })}, <RelativeTime at={at} />
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function CalendarSkeleton() {
  return (
    <Loading>
      <Page>
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40 rounded-lg" />
        <Skeleton className="h-128 rounded-lg" />
      </Page>
    </Loading>
  );
}

export function Component() {
  const { t } = useTranslation();
  const format = useFormat();
  const isWide = useIsWide();
  const [params] = useSearchParams();
  // An address can be edited by hand. Anything else than a date opens the current week.
  const day = /^\d{4}-\d{2}-\d{2}$/.exec(params.get("week") ?? "")?.[0];
  const { data, error, refetch } = useCalendar(day);
  if (isProfileMissing(error)) {
    return (
      <EmptyState
        icon={CalendarDays}
        title={t("nav.noProfile")}
        hint={t("errors.profile_missing")}
      />
    );
  }
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <CalendarSkeleton />;
  return (
    <Page>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">
            {format.dayRange(data.first_day, data.last_day)}
          </h2>
          <p className="mt-1 text-sm text-muted">
            {t(data.is_current ? "calendar.freeLeft" : "calendar.freeWeek", {
              hours: data.free_hours,
            })}
          </p>
        </div>
        <Weeks week={data} />
      </div>
      <Interviews week={data} />
      <Panel title={t("calendar.week")} hint={t("calendar.weekHint")}>
        {isWide ? <Grid week={data} /> : <Agenda week={data} />}
        <Legend />
      </Panel>
      <Calendars calendars={data.calendars} />
    </Page>
  );
}
