import { SearchX, Send, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { ApplicationState, ApplicationSummary } from "@/api/client";
import { useApplications } from "@/api/queries";
import { Page } from "@/components/page";
import { Pagination } from "@/components/pagination";
import { RelativeTime } from "@/components/relative-time";
import { SearchField } from "@/components/search-field";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { SkeletonRows } from "@/components/ui/skeleton";
import { JobLink } from "@/job/job-link";
import { Score } from "@/job/score";
import { JobStatusIcon, JobStatusLabel, OpenReply } from "@/job/status";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { useAddressFilters } from "@/lib/use-address-filters";
import { useIsWide } from "@/lib/use-media-query";
import { APPLICATION_STATES } from "./application-states";

const SORTS = ["changed", "score", "company"] as const;
/** What belongs to a group is decided by the API, for the numbers on the overview as well. */
const GROUPS = ["submitted", "open_reply"] as const;

interface TabsProps {
  /** Null stands for all of them, undefined for another kind of list. */
  value: ApplicationState | null | undefined;
  counts: Partial<Record<ApplicationState, number>>;
  onChange: (state: ApplicationState | null) => void;
}

function StateTabs({ value, counts, onChange }: TabsProps) {
  const { t } = useTranslation();
  const format = useFormat();
  const all = Object.values(counts).reduce((sum, count) => sum + count, 0);
  const choices = [
    { state: null, label: t("common.all"), count: all },
    // Most states are empty most of the time, and would only hide the others.
    ...APPLICATION_STATES.filter((state) => counts[state] || state === value).map((state) => ({
      state,
      label: t(`status.${state}`),
      count: counts[state] ?? 0,
    })),
  ];
  return (
    <div role="group" aria-label={t("applications.state")} className="flex flex-wrap gap-1.5">
      {choices.map(({ state, label, count }) => {
        const isChosen = value === state;
        return (
          <button
            key={label}
            type="button"
            aria-pressed={isChosen}
            onClick={() => {
              onChange(state);
            }}
            className={cn(
              "flex h-8 pointer-coarse:h-10 items-center gap-1.5 rounded-md border px-2.5 text-sm transition-colors duration-150",
              isChosen
                ? "border-accent bg-card font-medium"
                : "border-transparent text-muted hover:bg-hover hover:text-foreground",
            )}
          >
            {state && <JobStatusIcon status={state} />}
            {label} <span className="font-mono text-xs text-muted">{format.number(count)}</span>
          </button>
        );
      })}
    </div>
  );
}

function ChangedAt({ at }: { at: string | null }) {
  const { t } = useTranslation();
  return at ? <RelativeTime at={at} /> : t("common.notRecorded");
}

function Channel({ channel }: { channel: ApplicationSummary["channel"] }) {
  const { t } = useTranslation();
  return channel ? t(`channel.${channel}`) : <span aria-hidden>–</span>;
}

function ApplicationTable({ items }: { items: ApplicationSummary[] }) {
  const { t } = useTranslation();
  const head = "px-3 py-2 font-normal whitespace-nowrap first:pl-4 last:pr-4";
  const cell = "px-3 py-2.5 align-middle first:pl-4 last:pr-4";
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">{t("nav.applications")}</caption>
      <thead className="border-b text-left text-muted">
        <tr>
          <th className={head}>{t("applications.state")}</th>
          <th className={head}>{t("applications.position")}</th>
          <th className={cn(head, "whitespace-normal")}>{t("match.label")}</th>
          <th className={head}>{t("applications.channel")}</th>
          <th className={cn(head, "text-right")}>{t("applications.changed")}</th>
        </tr>
      </thead>
      <tbody className="divide-y">
        {items.map((item) => (
          <tr key={item.job_id} className="relative transition-colors duration-150 hover:bg-hover">
            <td className={cell}>
              <JobStatusLabel status={item.state} />
              {item.open_reply && <OpenReply />}
            </td>
            <td className={cn(cell, "w-1/2")}>
              <JobLink id={item.job_id} title={item.title} isRow />
              <span className="block text-muted">{item.company || t("common.noCompany")}</span>
            </td>
            <td className={cell}>
              <Score match={item.match} />
            </td>
            <td className={cn(cell, "text-muted")}>
              <Channel channel={item.channel} />
            </td>
            <td className={cn(cell, "text-right whitespace-nowrap text-muted")}>
              <ChangedAt at={item.changed_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ApplicationCards({ items }: { items: ApplicationSummary[] }) {
  const { t } = useTranslation();
  return (
    <ul className="divide-y">
      {items.map((item) => (
        <li
          key={item.job_id}
          className="relative px-4 py-3 transition-colors duration-150 hover:bg-hover"
        >
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <JobLink id={item.job_id} title={item.title} isRow />
              <p className="text-sm text-muted">{item.company || t("common.noCompany")}</p>
            </div>
            <Score match={item.match} className="shrink-0" />
          </div>
          <div className="mt-2 flex items-center justify-between gap-4 text-sm">
            <span>
              <JobStatusLabel status={item.state} />
              {item.open_reply && <OpenReply />}
            </span>
            <span className="self-end text-muted">
              <ChangedAt at={item.changed_at} />
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function Component() {
  const { t } = useTranslation();
  const isWide = useIsWide();
  const address = useAddressFilters();
  const q = address.text("q").slice(0, 100);
  const state = address.choice("state", APPLICATION_STATES);
  const group = address.choice("group", GROUPS);
  const sort = address.choice("sort", SORTS) ?? "changed";
  const { data, error, refetch, isPlaceholderData } = useApplications({
    q,
    sort,
    order: sort === "company" ? "asc" : "desc",
    page: address.page(),
    ...(state ? { state: [state] } : {}),
    ...(group ? { group } : {}),
  });
  const clear = () => {
    address.change({ q: null, state: null, group: null });
  };
  const isEmpty = data && Object.values(data.states).every((count) => count === 0);

  return (
    <Page>
      <div className="flex flex-wrap items-center gap-2">
        <SearchField
          label={t("applications.search")}
          value={q}
          onChange={(text) => {
            address.change({ q: text });
          }}
          className="w-full sm:w-64"
        />
        <Select
          label={t("common.sortBy")}
          value={sort}
          options={SORTS.map((one) => ({ value: one, label: t(`applications.sort.${one}`) }))}
          onChange={(one) => {
            address.change({ sort: one === "changed" ? null : one });
          }}
        />
        {group && (
          <Button
            aria-label={t(`applications.group.${group}Remove`)}
            className="border-accent px-2.5 hover:border-accent"
            onClick={() => {
              address.change({ group: null });
            }}
          >
            {t(`applications.group.${group}`)}
            <X className="text-muted" aria-hidden />
          </Button>
        )}
        {(q || state || group) && (
          <Button variant="ghost" onClick={clear}>
            {t("common.clear")}
          </Button>
        )}
      </div>
      <StateTabs
        value={state ?? (group ? undefined : null)}
        counts={data?.states ?? {}}
        onChange={(next) => {
          address.change({ state: next, group: null });
        }}
      />
      <p className="text-sm text-muted" aria-live="polite">
        {data
          ? t(group === "submitted" ? "applications.submitted" : "applications.count", {
              count: data.total,
            })
          : " "}
      </p>
      <div
        className={cn(
          "overflow-hidden rounded-lg border bg-card transition-opacity duration-150",
          isPlaceholderData && "opacity-60",
        )}
      >
        {error && !data ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : !data ? (
          <Loading>
            <SkeletonRows count={6} />
          </Loading>
        ) : data.items.length > 0 ? (
          <>
            {isWide ? (
              <ApplicationTable items={data.items} />
            ) : (
              <ApplicationCards items={data.items} />
            )}
            <div className="border-t empty:hidden">
              <Pagination
                page={data.page}
                pages={data.pages}
                onChange={(page) => {
                  address.change({ page: String(page) });
                }}
              />
            </div>
          </>
        ) : isEmpty ? (
          <EmptyState
            icon={Send}
            title={t("applications.empty")}
            hint={t("applications.emptyHint")}
          />
        ) : (
          <EmptyState
            icon={SearchX}
            title={t("applications.noMatch")}
            hint={t("applications.noMatchHint")}
            action={<Button onClick={clear}>{t("common.clear")}</Button>}
          />
        )}
      </div>
      <p className="text-sm text-muted">{t("applications.note")}</p>
    </Page>
  );
}
