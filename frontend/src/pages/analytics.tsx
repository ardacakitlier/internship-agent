import { ChartNoAxesColumn } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Analytics as Data } from "@/api/client";
import { useAnalytics } from "@/api/queries";
import { ChartPanel, type Day, TimeBars } from "@/components/chart";
import { Figure, Figures } from "@/components/figures";
import { Page } from "@/components/page";
import { Fact, Facts, Panel } from "@/components/panel";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Meter } from "@/components/ui/meter";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { SourceName } from "@/job/facts";
import { JobLink } from "@/job/job-link";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { useAddressFilters } from "@/lib/use-address-filters";
import { useIsWide } from "@/lib/use-media-query";

type Reached = Data["course"][number];
type Period = Data["weeks"][number];
type Cost = Data["ai"]["cost"];

const OUTCOMES = ["answered", "interview", "job_offer"] as const;
const STEPS = ["found", "suggested", "letter", "applied"] as const;
const PERIODS = ["weeks", "months"] as const;
const GROUPS = ["companies", "positions", "sources"] as const;
const COLUMNS = ["listings", "suggested", "applied", "answered", "interviews"] as const;
const FIRST_GROUPS = 8;
const FIRST_OVERDUE = 4;
/** Below this, the API gives no percentage. */
const FEWEST_FOR_PERCENT = 10;

const reached = (data: Data, step: Reached["step"]) => data.course.find((one) => one.step === step);

function Rates({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const applied = reached(data, "applied")?.count ?? 0;
  return (
    <div className="space-y-2">
      <Figures>
        <Figure
          to="/applications?group=submitted"
          name={t("analytics.submitted")}
          value={format.number(applied)}
        />
        {OUTCOMES.map((step) => {
          const { count = 0, percent = null } = reached(data, step) ?? {};
          return (
            <Figure
              key={step}
              name={t(`analytics.outcome.${step}`)}
              value={percent === null ? format.number(count) : format.percent(percent)}
              hint={
                applied === 0
                  ? t("analytics.nothingSubmitted")
                  : t("analytics.ofApplications", { part: count, count: applied })
              }
            />
          );
        })}
      </Figures>
      <p className="text-sm text-muted">
        {t("analytics.counting")}
        {applied < FEWEST_FOR_PERCENT && (
          <> {t("analytics.tooFew", { count: FEWEST_FOR_PERCENT })}</>
        )}
      </p>
    </div>
  );
}

function Course({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <Panel title={t("analytics.course")} hint={t("analytics.courseHint")}>
      <ol className="divide-y">
        {STEPS.map((step) => {
          const { count = 0, base, base_count: total, percent } = reached(data, step) ?? {};
          return (
            <li key={step} className="px-4 py-3">
              <p className="flex items-baseline gap-3 text-sm">
                {t(`analytics.step.${step}`)}
                <span className="ml-auto text-lg font-semibold tabular-nums">
                  {format.number(count)}
                </span>
              </p>
              <Meter value={count} max={total ?? count} className="mt-1.5 h-2" />
              {(base === "found" || base === "suggested") && percent != null && (
                <p className="mt-1.5 text-sm text-muted">
                  {t(`analytics.of.${base}`, { percent: format.percent(percent) })}
                </p>
              )}
            </li>
          );
        })}
      </ol>
    </Panel>
  );
}

function Overdue({ data }: { data: Data["answers"] }) {
  const { t } = useTranslation();
  const [isWhole, setIsWhole] = useState(false);
  const { overdue } = data;
  return (
    <div className="border-t px-4 py-3">
      <h3 className="mb-1.5 text-sm text-muted">
        {t("analytics.overdue", { count: data.patience_days })}
      </h3>
      <ul className="space-y-1.5 text-sm">
        {overdue.slice(0, isWhole ? undefined : FIRST_OVERDUE).map((one) => (
          <li key={one.job_id} className="flex items-baseline justify-between gap-4">
            <span className="min-w-0">
              <JobLink id={one.job_id} title={one.title} />{" "}
              <span className="text-muted">{one.company || t("common.noCompany")}</span>
            </span>
            <span className="shrink-0 text-muted">{t("analytics.days", { count: one.days })}</span>
          </li>
        ))}
      </ul>
      {overdue.length > FIRST_OVERDUE && !isWhole && (
        <Button
          className="mt-3"
          onClick={() => {
            setIsWhole(true);
          }}
        >
          {t("analytics.showOverdue", { count: overdue.length })}
        </Button>
      )}
    </div>
  );
}

function Answers({ data }: { data: Data["answers"] }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { median_days: median, fastest_days: from, slowest_days: to } = data;
  return (
    <Panel title={t("analytics.answers")}>
      <Facts>
        <Fact name={t("analytics.median")}>
          {median === null ? (
            <span className="font-normal text-muted">{t("analytics.noAnswers")}</span>
          ) : (
            t("analytics.days", { count: median })
          )}
        </Fact>
        {from !== null && to !== null && from !== to && (
          <Fact name={t("analytics.range")}>{t("analytics.rangeDays", { from, to })}</Fact>
        )}
        <Fact name={t("analytics.waiting", { count: data.patience_days })}>
          {format.number(data.waiting)}
        </Fact>
        {data.to_read > 0 && (
          <Fact name={t("analytics.toRead")}>
            <Link
              to="/applications?group=open_reply"
              className="text-accent-text underline-offset-4 hover:underline"
            >
              {format.number(data.to_read)}
            </Link>
          </Fact>
        )}
      </Facts>
      {data.overdue.length > 0 && <Overdue data={data} />}
    </Panel>
  );
}

function useCostText() {
  const { t } = useTranslation();
  const format = useFormat();
  return ({ usd, calls_without_price: missing }: Cost): string => {
    if (usd === null) return t("usage.costNone");
    const text = `≈ ${format.usd(usd)}`;
    return missing > 0 ? t("analytics.incomplete", { cost: text }) : text;
  };
}

const CHARTS = ["found", "suggested", "applied", "answered", "ai_requests", "cost"] as const;

function Trends({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const costText = useCostText();
  const address = useAddressFilters();
  const chosen = address.choice("by", PERIODS) ?? "weeks";
  const isWeeks = chosen === "weeks";
  const periods = data[chosen];
  const days = periods.map((one): Day => ({
    day: one.first_day,
    last_day: one.last_day,
    found: one.found,
    suggested: one.suggested,
    applied: one.applied,
    answered: one.answered,
    ai_requests: one.ai_requests,
    cost: one.ai_cost.usd,
  }));
  const hasAi = data.ai.requests > 0;
  const charts = CHARTS.filter(
    (one) =>
      (one !== "ai_requests" || hasAi) && (one !== "cost" || (hasAi && data.ai.cost.usd !== null)),
  );
  const byDay = new Map(periods.map((one): [string, Period] => [one.first_day, one]));
  const exactCost = ({ day }: Day) => {
    const cost = byDay.get(day)?.ai_cost;
    return cost ? costText(cost) : "";
  };
  const short = isWeeks ? format.day : format.month;
  const long = ({ day, last_day: last }: Day) => {
    const period = isWeeks ? format.dayRange(day, String(last)) : format.longMonth(day);
    return day === days.at(-1)?.day ? t("analytics.soFar", { period }) : period;
  };
  return (
    <ChartPanel
      title={t("analytics.trends")}
      hint={
        data.first_day
          ? t("analytics.trendsHint", { date: format.date(`${data.first_day}T12:00:00`) })
          : undefined
      }
      data={days}
      unit={t(isWeeks ? "analytics.week" : "analytics.month")}
      short={isWeeks ? format.day : format.longMonth}
      columns={charts.map((one) => ({
        label: t(`analytics.chart.${one}`),
        value: (day) => (one === "cost" ? exactCost(day) : format.number(Number(day[one]))),
      }))}
      controls={
        <Segmented
          label={t("analytics.period")}
          value={chosen}
          choices={PERIODS.map((value) => ({ value, label: t(`analytics.periods.${value}`) }))}
          onChange={(value) => {
            address.change({ by: value === "weeks" ? null : value });
          }}
        />
      }
    >
      {days.length === 0 ? (
        <p className="py-10 text-center text-sm text-muted">
          {t(`analytics.trendsEmpty.${chosen}`)}
        </p>
      ) : (
        <div className={cn("grid gap-6 sm:grid-cols-2", charts.length > 4 ? "xl:grid-cols-3" : "")}>
          {charts.map((one) => (
            <div key={one} className="min-w-0">
              <h3 className="mb-2 text-sm text-muted">{t(`analytics.chart.${one}`)}</h3>
              <TimeBars
                data={days}
                height={150}
                series={[{ key: one, label: t(`analytics.chart.${one}`), color: "var(--chart-1)" }]}
                short={short}
                long={long}
                {...(one === "cost" && { value: format.usd, exact: exactCost })}
                isLastOpen
              />
              {one === "cost" && periods.some((each) => each.ai_cost.calls_without_price > 0) && (
                <p className="mt-2 text-xs text-muted">{t("analytics.costGaps")}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </ChartPanel>
  );
}

interface Group {
  key: string;
  name: ReactNode;
  numbers: Data["sources"][number];
}

function useGroups(data: Data, by: (typeof GROUPS)[number]): Group[] {
  const { t } = useTranslation();
  if (by === "positions") {
    return data.positions.map((one) => ({
      key: one.name,
      name: t(`analytics.position.${one.name}`),
      numbers: one,
    }));
  }
  if (by === "sources") {
    return data.sources.map((one) => ({
      key: one.name,
      name: <SourceName source={one.name} />,
      numbers: one,
    }));
  }
  return data.companies.map((one) => ({
    key: one.search,
    name: (
      <Link
        to={`/discover?q=${encodeURIComponent(one.search)}`}
        className="underline-offset-4 hover:underline"
      >
        {one.name}
      </Link>
    ),
    numbers: one,
  }));
}

function Count({ value }: { value: number }) {
  const format = useFormat();
  return <span className={cn(value === 0 && "text-muted")}>{format.number(value)}</span>;
}

function GroupTable({ head, groups }: { head: string; groups: Group[] }) {
  const { t } = useTranslation();
  return (
    <table className="w-full text-sm">
      <thead className="border-b text-muted">
        <tr>
          <th scope="col" className="px-2 py-2 first:pl-4 last:pr-4 text-left font-normal">
            {head}
          </th>
          {COLUMNS.map((column) => (
            <th
              key={column}
              scope="col"
              className="px-2 py-2 first:pl-4 last:pr-4 text-right font-normal"
            >
              {t(`analytics.column.${column}`)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-y">
        {groups.map(({ key, name, numbers }) => (
          <tr key={key}>
            <th
              scope="row"
              className="px-2 py-2 first:pl-4 last:pr-4 text-left font-medium wrap-anywhere"
            >
              {name}
            </th>
            {COLUMNS.map((column) => (
              <td key={column} className="px-2 py-2 first:pl-4 last:pr-4 text-right tabular-nums">
                <Count value={numbers[column]} />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function GroupCards({ groups }: { groups: Group[] }) {
  const { t } = useTranslation();
  return (
    <ul className="divide-y">
      {groups.map(({ key, name, numbers }) => (
        <li key={key} className="px-4 py-3">
          <p className="text-sm font-medium wrap-anywhere">{name}</p>
          <dl className="mt-1.5 flex flex-wrap justify-between gap-x-3 gap-y-1">
            {COLUMNS.map((column) => (
              <div key={column}>
                <dt className="text-xs text-muted">{t(`analytics.column.${column}`)}</dt>
                <dd className="text-sm tabular-nums">
                  <Count value={numbers[column]} />
                </dd>
              </div>
            ))}
          </dl>
        </li>
      ))}
    </ul>
  );
}

function Groups({ data }: { data: Data }) {
  const { t } = useTranslation();
  const isWide = useIsWide();
  const address = useAddressFilters();
  const by = address.choice("group", GROUPS) ?? "companies";
  const [isWhole, setIsWhole] = useState(false);
  const groups = useGroups(data, by);
  const shown = isWhole ? groups : groups.slice(0, FIRST_GROUPS);
  return (
    <Panel title={t("analytics.groups")} hint={t(`analytics.groupHint.${by}`)}>
      <div className="border-b px-4 py-3">
        <Segmented
          label={t("analytics.groupBy")}
          value={by}
          choices={GROUPS.map((value) => ({ value, label: t(`analytics.by.${value}`) }))}
          onChange={(value) => {
            address.change({ group: value === "companies" ? null : value });
          }}
        />
      </div>
      {isWide ? (
        <GroupTable head={t(`analytics.name.${by}`)} groups={shown} />
      ) : (
        <GroupCards groups={shown} />
      )}
      {groups.length > shown.length && (
        <div className="border-t px-4 py-3">
          <Button
            onClick={() => {
              setIsWhole(true);
            }}
          >
            {t("analytics.showAll", { count: groups.length })}
          </Button>
        </div>
      )}
      {by === "companies" && data.without_company > 0 && (
        <p className="border-t px-4 py-3 text-sm text-muted">
          {t("analytics.withoutCompany", { count: data.without_company })}
        </p>
      )}
    </Panel>
  );
}

function AiCost({ data }: { data: Data["ai"] }) {
  const { t } = useTranslation();
  const format = useFormat();
  const costText = useCostText();
  const used = data.operations.filter(({ count }) => count > 0);
  const limits = (
    <Link
      to="/usage"
      className="shrink-0 rounded-sm text-sm text-accent-text underline-offset-4 hover:underline"
    >
      {t("analytics.aiLimits")}
    </Link>
  );
  if (used.length === 0) {
    return (
      <Panel title={t("analytics.ai")} action={limits}>
        <p className="px-4 py-6 text-sm text-muted">{t("analytics.aiEmpty")}</p>
      </Panel>
    );
  }
  const head = "px-2 py-2 text-right font-normal first:pl-4 last:pr-4";
  const cell = "px-2 py-2.5 text-right font-mono first:pl-4 last:pr-4";
  return (
    <Panel title={t("analytics.ai")} hint={t("analytics.aiHint")} action={limits}>
      <table className="w-full text-sm">
        <thead className="border-b text-muted">
          <tr>
            <th scope="col" className="px-2 py-2 text-left font-normal first:pl-4 last:pr-4">
              {t("analytics.work")}
            </th>
            <th scope="col" className={head}>
              {t("analytics.count")}
            </th>
            <th scope="col" className={head}>
              {t("analytics.each")}
            </th>
            <th scope="col" className={head}>
              {t("analytics.total")}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {used.map(({ operation, count, cost, usd_each: each }) => (
            <tr key={operation}>
              <th scope="row" className="px-2 py-2.5 text-left font-normal first:pl-4 last:pr-4">
                {t(`analytics.operation.${operation}`)}
              </th>
              <td className={cell}>{format.number(count)}</td>
              <td className={cell}>{each === null ? "–" : format.usd(each)}</td>
              <td className={cell}>{cost.usd === null ? "–" : format.usd(cost.usd)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Facts className="border-t">
        <Fact name={t("usage.cost")}>{costText(data.cost)}</Fact>
        {data.usd_per_application !== null && (
          <Fact name={t("analytics.perApplication")}>≈ {format.usd(data.usd_per_application)}</Fact>
        )}
      </Facts>
      <p className="border-t px-4 py-3 text-sm text-muted">
        {data.cost.calls_without_price > 0 && data.cost.usd !== null && (
          <>{t("analytics.missingPrice", { count: data.cost.calls_without_price })} </>
        )}
        {data.usd_per_application !== null && <>{t("analytics.perApplicationHint")} </>}
        {t(data.has_prices ? "usage.costNote" : "usage.costSetup")}
      </p>
    </Panel>
  );
}

function AnalyticsSkeleton() {
  return (
    <Loading>
      <Skeleton className="h-28 rounded-lg" />
      <div className="mt-5 grid gap-5 lg:grid-cols-[3fr_2fr]">
        <Skeleton className="h-80 rounded-lg" />
        <Skeleton className="h-80 rounded-lg" />
      </div>
      <Skeleton className="mt-5 h-96 rounded-lg" />
    </Loading>
  );
}

export function Component() {
  const { t } = useTranslation();
  const { data, error, refetch } = useAnalytics();
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (data && reached(data, "found")?.count === 0) {
    return (
      <Page>
        <EmptyState
          icon={ChartNoAxesColumn}
          title={t("overview.empty")}
          hint={t("overview.emptyHint")}
          className="rounded-lg border bg-card"
        />
      </Page>
    );
  }
  return (
    <Page>
      {data ? (
        <>
          <Rates data={data} />
          <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
            <Course data={data} />
            <Answers data={data.answers} />
          </div>
          <Trends data={data} />
          <div className="grid items-start gap-5 xl:grid-cols-[3fr_2fr]">
            <Groups data={data} />
            <AiCost data={data.ai} />
          </div>
        </>
      ) : (
        <AnalyticsSkeleton />
      )}
    </Page>
  );
}
