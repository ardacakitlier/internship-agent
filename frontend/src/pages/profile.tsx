import { FileCheck, FileX, UserRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { isProfileMissing, type ProfileView } from "@/api/client";
import { useProfile } from "@/api/queries";
import { Page } from "@/components/page";
import { Fact, Facts, Panel } from "@/components/panel";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

type Availability = ProfileView["availability"];
type DayPlan = Availability["days"][number];

function toMinutes(time: string): number {
  const [hours = 0, minutes = 0] = time.split(":").map(Number);
  return hours * 60 + minutes;
}

/** The part of the day that is drawn: work hours, and classes outside of them. */
function shownHours({ work_start, work_end, days }: Availability) {
  const busy = days.flatMap((day) => day.busy);
  const start = Math.min(toMinutes(work_start), ...busy.map((time) => toMinutes(time.start)));
  const end = Math.max(toMinutes(work_end), ...busy.map((time) => toMinutes(time.end)));
  return { start: Math.floor(start / 60) * 60, end: Math.ceil(end / 60) * 60 };
}

const DAY_COLUMNS = "grid-cols-[1fr_auto] lg:grid-cols-[2.75rem_1fr_7.5rem]";

function DayRow({ plan, start, end }: { plan: DayPlan; start: number; end: number }) {
  const { t } = useTranslation();
  const format = useFormat();
  const percent = (minutes: number) => `${((minutes - start) / (end - start)) * 100}%`;
  const isCounted = plan.counted_hours > 0;
  const busy = plan.busy.map(({ start: from, end: to, label }, index) => ({
    ...{ index, from, to, label },
    text: `${label || t("profile.busy")}, ${from}–${to}`,
  }));
  return (
    <li className={cn("grid items-center gap-x-3 gap-y-1.5", DAY_COLUMNS)}>
      <span className="text-sm font-medium">{format.weekday(plan.day)}</span>
      <span className="flex justify-end gap-x-2 text-sm lg:order-1 lg:flex-col lg:text-right">
        <span className={cn(!isCounted && "text-muted")}>
          {t("profile.freeHours", { hours: plan.free_hours })}
        </span>
        <span className="text-muted">
          {isCounted
            ? t("profile.countedHours", { hours: plan.counted_hours })
            : t("profile.tooShort")}
        </span>
      </span>
      <div
        aria-hidden
        className={cn(
          "relative h-3 overflow-hidden rounded-sm max-lg:col-span-2 lg:h-10 lg:rounded-md",
          isCounted ? "bg-accent/15" : "bg-hover",
        )}
      >
        {busy.map(({ index, from, to, label, text }) => (
          <span
            key={index}
            title={text}
            className="absolute inset-y-0 flex items-center overflow-hidden border-x-2 border-card bg-border-strong lg:px-1.5"
            style={{
              left: percent(toMinutes(from)),
              width: `calc(${percent(toMinutes(to))} - ${percent(toMinutes(from))})`,
            }}
          >
            <span className="truncate text-xs max-lg:hidden">{label || `${from}–${to}`}</span>
          </span>
        ))}
      </div>
      {/* On a narrow screen a class is too thin for its name, so the names stand below. */}
      {busy.length > 0 && (
        <ul className="col-span-2 flex flex-wrap gap-x-4 text-sm text-muted lg:sr-only">
          {busy.map(({ index, text }) => (
            <li key={index}>{text}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

function Week({ availability }: { availability: Availability }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { start, end } = shownHours(availability);
  const hours: number[] = [];
  for (let minute = start; minute <= end; minute += 120) hours.push(minute);
  return (
    <Panel
      title={t("profile.week")}
      hint={t("profile.weekHint", {
        start: availability.work_start,
        end: availability.work_end,
        shortest: availability.shortest_shift_hours,
        longest: availability.longest_shift_hours,
      })}
      action={
        <span className="shrink-0 text-sm font-medium">
          {t("profile.weekTotal", { hours: availability.weekly_hours })}
        </span>
      }
    >
      <div className="p-4">
        {availability.has_imported_classes && (
          <p className="mb-4 text-sm text-muted">{t("profile.imported")}</p>
        )}
        <ol className="space-y-4 lg:space-y-1.5">
          {availability.days.map((plan) => (
            <DayRow key={plan.day} plan={plan} start={start} end={end} />
          ))}
        </ol>
        <div aria-hidden className={cn("mt-2 grid gap-x-3", DAY_COLUMNS)}>
          <div className="relative col-span-2 h-4 lg:col-span-1 lg:col-start-2 font-mono text-xs text-muted">
            {hours.map((minute, index) => (
              <span
                key={minute}
                className={cn("absolute -translate-x-1/2", index === 0 && "translate-x-0")}
                style={{ left: `${((minute - start) / (end - start)) * 100}%` }}
              >
                {format.number(minute / 60)}
              </span>
            ))}
          </div>
        </div>
      </div>
    </Panel>
  );
}

function Tags({ items }: { items: string[] }) {
  const { t } = useTranslation();
  if (items.length === 0) {
    return <p className="p-4 text-sm text-muted">{t("profile.nothing")}</p>;
  }
  return (
    <ul className="flex flex-wrap gap-1.5 p-4">
      {items.map((item) => (
        <li key={item} className="rounded-md border bg-background px-2 py-1 text-sm wrap-anywhere">
          {item}
        </li>
      ))}
    </ul>
  );
}

function ProfileSkeleton() {
  return (
    <Loading>
      <Page>
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-80 rounded-lg" />
        <div className="grid gap-5 lg:grid-cols-2">
          <Skeleton className="h-48 rounded-lg" />
          <Skeleton className="h-48 rounded-lg" />
        </div>
      </Page>
    </Loading>
  );
}

export function Component() {
  const { t } = useTranslation();
  const format = useFormat();
  const { data, error, refetch } = useProfile();
  if (isProfileMissing(error)) {
    return (
      <EmptyState icon={UserRound} title={t("nav.noProfile")} hint={t("errors.profile_missing")} />
    );
  }
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <ProfileSkeleton />;
  const { education, commute } = data;
  return (
    <Page>
      <div>
        <h2 className="text-2xl font-semibold tracking-tight wrap-anywhere">{data.name}</h2>
        <p className="mt-1 text-sm text-muted">{t("profile.readOnly")}</p>
      </div>
      <Week availability={data.availability} />
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title={t("profile.education")}>
          <Facts>
            <Fact name={t("profile.university")}>{education.university}</Fact>
            <Fact name={t("profile.degree")}>{education.degree}</Fact>
            <Fact name={t("profile.year")}>{t("profile.yearValue", { year: education.year })}</Fact>
            <Fact name={t("profile.graduation")}>{education.graduation}</Fact>
          </Facts>
        </Panel>
        <Panel title={t("profile.languages")}>
          {data.languages.length === 0 ? (
            <Tags items={[]} />
          ) : (
            <Facts>
              {data.languages.map(({ code, level }) => (
                <Fact key={code} name={format.language(code)}>
                  <span className="font-mono">{level}</span>
                </Fact>
              ))}
            </Facts>
          )}
        </Panel>
        <Panel title={t("profile.skills")}>
          <Tags
            items={data.skills.map((skill) => {
              const level = data.skill_levels[skill];
              return level ? `${skill} (${t(`skillLevel.${level}`)})` : skill;
            })}
          />
        </Panel>
        <Panel title={t("profile.interests")}>
          <Tags items={data.interests} />
        </Panel>
        <Panel title={t("profile.search")}>
          <Facts>
            <Fact name={t("profile.maxCommute")}>
              {t("common.minutes", { count: commute.max_minutes })}
            </Fact>
            <Fact name={t("profile.remote")}>
              {t(commute.accepts_remote ? "profile.yes" : "profile.no")}
            </Fact>
            <Fact name={t("profile.minScore")}>{format.number(data.min_score)}</Fact>
            <Fact name={t("profile.maxOffers")}>{format.number(data.max_offers_per_day)}</Fact>
          </Facts>
        </Panel>
        <Panel title={t("profile.cv")}>
          <div className="flex gap-3 p-4">
            {data.has_cv ? (
              <FileCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
            ) : (
              <FileX className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
            )}
            <div>
              <p className="text-sm font-medium">
                {t(data.has_cv ? "profile.cvYes" : "profile.cvNo")}
              </p>
              <p className="mt-0.5 text-sm text-muted">{t("profile.cvHint")}</p>
            </div>
          </div>
        </Panel>
      </div>
    </Page>
  );
}
