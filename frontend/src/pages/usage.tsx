import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { Quota, Usage as Data } from "@/api/client";
import { useUsage } from "@/api/queries";
import { ChartPanel, type Column, DailyBars, type Day } from "@/components/chart";
import { FallbackStatus } from "@/components/fallback-status";
import { Page } from "@/components/page";
import { Fact, Facts, Panel } from "@/components/panel";
import { ErrorState, Loading } from "@/components/states";
import { Meter } from "@/components/ui/meter";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { useFormat } from "@/lib/format";
import { useAddressFilters } from "@/lib/use-address-filters";

const RANGES = ["7", "30", "90"] as const;

function Mode({ data }: { data: Data }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("usage.mode")}>
      <div className="px-4 py-3">
        <p className="text-xl font-semibold tracking-tight">{t(`usage.modes.${data.mode}`)}</p>
        <p className="mt-1 max-w-prose text-sm text-muted">{t(`usage.modeHint.${data.mode}`)}</p>
      </div>
      {data.mode !== "free" && (
        <Facts className="border-t">
          <Fact name={t("usage.assessModel")}>
            <span className="font-mono">{data.assess_model}</span>
          </Fact>
          <Fact name={t("usage.letterModel")}>
            <span className="font-mono">{data.letter_model}</span>
          </Fact>
        </Facts>
      )}
      {data.fallback && (
        <div className="border-t px-4 py-3">
          <h3 className="mb-1.5 text-sm text-muted">{t("usage.fallback")}</h3>
          <FallbackStatus fallback={data.fallback} />
        </div>
      )}
    </Panel>
  );
}

function QuotaCell({ name, quota }: { name: string; quota: Quota }) {
  const { t } = useTranslation();
  const used = t("usage.used", { used: quota.used, limit: quota.limit });
  return (
    <div className="bg-card p-4">
      <p className="text-sm text-muted">{name}</p>
      {quota.limit === 0 ? (
        <p className="mt-1 text-sm">{t("usage.noLimit")}</p>
      ) : (
        <>
          <p className="mt-1 text-xl font-semibold tracking-tight tabular-nums">
            {t("usage.remaining", { count: quota.remaining })}
          </p>
          <Meter
            value={Math.min(quota.used, quota.limit)}
            max={quota.limit}
            className="mt-2.5"
            fillClassName={quota.remaining === 0 ? "bg-warning" : undefined}
          />
          <p className="mt-2 text-xs text-muted">{used}</p>
        </>
      )}
    </div>
  );
}

function Limits({ data }: { data: Data }) {
  const { t } = useTranslation();
  const periods = [
    { name: t("usage.today"), totals: data.today },
    { name: t("usage.month"), totals: data.month },
  ];
  return (
    <Panel title={t("usage.limits")} hint={t("usage.limitsHint", { timezone: data.timezone })}>
      <div className="grid gap-px bg-border sm:grid-cols-2">
        {periods.map(({ name, totals }) => (
          <div key={name} className="bg-card">
            <h3 className="px-4 pt-3.5 text-sm font-medium">{name}</h3>
            <div className="grid grid-cols-2">
              <QuotaCell name={t("usage.assessments")} quota={totals.assessments} />
              <QuotaCell name={t("usage.letters")} quota={totals.letters} />
            </div>
          </div>
        ))}
      </div>
    </Panel>
  );
}

function Totals({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { today, month } = data;

  const cost = ({ usd, calls_without_price: missing }: Data["today"]["cost"]): ReactNode => (
    <>
      {usd === null ? (
        <span className="font-sans text-muted">{t("usage.costNone")}</span>
      ) : (
        <span className="whitespace-nowrap">≈ {format.usd(usd)}</span>
      )}
      {usd !== null && missing > 0 && (
        <span className="block font-sans text-sm text-warning">{t("usage.incomplete")}</span>
      )}
    </>
  );
  const incomplete = [
    { period: t("usage.today"), cost: today.cost },
    { period: t("usage.month"), cost: month.cost },
  ].filter(({ cost: { usd, calls_without_price: missing } }) => usd !== null && missing > 0);
  const rows: { name: string; hint?: string; today: ReactNode; month: ReactNode }[] = [
    {
      name: t("usage.input"),
      today: format.number(today.input_tokens),
      month: format.number(month.input_tokens),
    },
    {
      name: t("usage.output"),
      today: format.number(today.output_tokens),
      month: format.number(month.output_tokens),
    },
    {
      name: t("usage.cacheHits"),
      hint: t("usage.cacheHint"),
      today: format.number(today.cache_hits),
      month: format.number(month.cache_hits),
    },
    {
      name: t("usage.failed"),
      today: format.number(today.failed),
      month: format.number(month.failed),
    },
    { name: t("usage.cost"), today: cost(today.cost), month: cost(month.cost) },
  ];
  return (
    <Panel title={t("usage.totals")}>
      <table className="w-full text-sm">
        <thead className="border-b text-muted">
          <tr>
            <td />
            <th scope="col" className="px-4 py-2 text-right font-normal">
              {t("usage.today")}
            </th>
            <th scope="col" className="px-4 py-2 text-right font-normal">
              {t("usage.month")}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((row) => (
            <tr key={row.name} className="align-top">
              <th scope="row" className="px-4 py-2.5 text-left font-normal">
                {row.name}
                {row.hint && <span className="block text-xs text-muted">{row.hint}</span>}
              </th>
              <td className="px-4 py-2.5 text-right font-mono font-medium">{row.today}</td>
              <td className="px-4 py-2.5 text-right font-mono font-medium">{row.month}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {incomplete.length > 0 && (
        <div className="flex gap-2 border-t px-4 py-3 text-sm">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <div>
            {incomplete.map(({ period, cost: { calls_without_price: count } }) => (
              <p key={period}>
                {period}: {t("usage.costPartial", { count })}
              </p>
            ))}
          </div>
        </div>
      )}
      <p className="border-t px-4 py-3 text-sm text-muted">
        {t(data.has_prices ? "usage.costNote" : "usage.costSetup")}
      </p>
    </Panel>
  );
}

function History({ data }: { data: Data }) {
  const { t } = useTranslation();
  const format = useFormat();
  const days = data.history.map((day): Day => ({
    day: day.day,
    assessments: day.assessments,
    letters: day.letters,
    cache_hits: day.cache_hits,
    input_tokens: day.input_tokens,
    output_tokens: day.output_tokens,
  }));
  const column = (key: string, label: string): Column => ({
    label,
    value: (day) => format.number(Number(day[key])),
  });
  const isEmpty = days.every((day) => !day.assessments && !day.letters && !day.input_tokens);
  const empty = <p className="py-10 text-center text-sm text-muted">{t("usage.empty")}</p>;
  const tokens = [
    { key: "input_tokens", label: t("usage.inputShort") },
    { key: "output_tokens", label: t("usage.outputShort") },
  ];
  return (
    <>
      <ChartPanel
        title={t("usage.requestsPerDay")}
        data={days}
        columns={[
          column("assessments", t("usage.assessments")),
          column("letters", t("usage.letters")),
          column("cache_hits", t("usage.cacheHits")),
        ]}
      >
        {isEmpty ? (
          empty
        ) : (
          <DailyBars
            data={days}
            height={220}
            series={[
              { key: "assessments", label: t("usage.assessments"), color: "var(--chart-1)" },
              { key: "letters", label: t("usage.letters"), color: "var(--chart-2)" },
            ]}
          />
        )}
      </ChartPanel>
      {/* Two charts, because input is many times larger and would hide the output. */}
      <ChartPanel
        title={t("usage.tokensPerDay")}
        data={days}
        columns={tokens.map(({ key, label }) => column(key, label))}
      >
        {isEmpty ? (
          empty
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            {tokens.map(({ key, label }) => (
              <div key={key} className="min-w-0">
                <h3 className="mb-2 text-sm text-muted">{label}</h3>
                <DailyBars
                  data={days}
                  height={160}
                  series={[{ key, label, color: "var(--muted)" }]}
                />
              </div>
            ))}
          </div>
        )}
      </ChartPanel>
    </>
  );
}

function UsageSkeleton() {
  return (
    <Loading>
      <Page>
        <div className="grid gap-5 lg:grid-cols-3">
          <Skeleton className="h-56 rounded-lg" />
          <Skeleton className="h-56 rounded-lg lg:col-span-2" />
        </div>
        <Skeleton className="h-72 rounded-lg" />
      </Page>
    </Loading>
  );
}

export function Component() {
  const { t } = useTranslation();
  const address = useAddressFilters();
  const range = address.choice("days", RANGES) ?? "30";
  const { data, error, refetch } = useUsage(Number(range));
  if (error && !data) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <UsageSkeleton />;
  return (
    <Page>
      <div className="grid items-start gap-5 lg:grid-cols-3">
        <div className="min-w-0 space-y-5">
          <Mode data={data} />
          <Totals data={data} />
        </div>
        <div className="min-w-0 space-y-5 lg:col-span-2">
          <Limits data={data} />
          <div className="flex justify-end">
            <Segmented
              label={t("usage.range")}
              value={range}
              choices={RANGES.map((one) => ({
                value: one,
                label: t("usage.days", { count: Number(one) }),
              }))}
              onChange={(one) => {
                address.change({ days: one === "30" ? null : one });
              }}
            />
          </div>
          <History data={data} />
        </div>
      </div>
    </Page>
  );
}
