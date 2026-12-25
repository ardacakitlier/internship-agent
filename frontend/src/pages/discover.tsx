import { Compass, SearchX, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { JobStatus, JobSummary, Position } from "@/api/client";
import { useJobFilterOptions, useJobs } from "@/api/queries";
import { Page } from "@/components/page";
import { Pagination } from "@/components/pagination";
import { RelativeTime } from "@/components/relative-time";
import { SearchField } from "@/components/search-field";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { MultiSelect } from "@/components/ui/multi-select";
import { Select } from "@/components/ui/select";
import { SkeletonRows } from "@/components/ui/skeleton";
import { CommuteText, SourceName, Unknown } from "@/job/facts";
import { JobLink } from "@/job/job-link";
import { ListingNotes } from "@/job/listing";
import { EligibilityLabel } from "@/job/eligibility";
import { Score } from "@/job/score";
import { JobStatusIcon, JobStatusLabel } from "@/job/status";
import { cn } from "@/lib/cn";
import { useAddressFilters } from "@/lib/use-address-filters";
import { useIsWide } from "@/lib/use-media-query";
import { SearchPanel } from "@/search/search-panel";

const STATUSES: JobStatus[] = ["new", "offered", "applied", "skipped", "rejected"];
const SORTS = ["score", "found", "posted", "company"] as const;
const WORK = ["remote", "hybrid", "office"] as const;
const MATCHES = ["open"] as const;
const POSITIONS: Position[] = [
  ...(["software", "backend", "frontend", "fullstack", "mobile", "data", "ai"] as const),
  ...(["testing", "support", "infrastructure", "security", "embedded", "other"] as const),
];
const SCORES = ["60", "70", "80", "90"] as const;
/** A choice needs a value, and the empty text is not allowed as one. */
const ANY = "any";

function useJobFilters() {
  const { t } = useTranslation();
  const address = useAddressFilters();
  const q = address.text("q").slice(0, 100);
  const status = address.choices("status", STATUSES);
  const place = address.text("location");
  const work = address.choice("work", WORK);
  const position = address.choice("field", POSITIONS);
  const score = Number(address.text("min_score"));
  const minScore = Number.isInteger(score) && score > 0 && score <= 100 ? score : undefined;
  const isOpenMatch = address.choice("match", MATCHES) === "open";
  const sort = address.choice("sort", SORTS) ?? "score";
  const page = address.page();
  return {
    ...{ q, status, place, work, position, minScore, isOpenMatch, sort, page },
    change: address.change,
    isFiltered: Boolean(q || status.length || place || work || position || minScore || isOpenMatch),
    clear: () => {
      const names = ["q", "status", "location", "work", "field", "min_score", "match"];
      address.change(Object.fromEntries(names.map((name) => [name, null])));
    },
    minScoreLabel: (value: number) => t("discover.minScoreValue", { score: value }),
    query: {
      q,
      status,
      page,
      sort,
      order: sort === "company" ? ("asc" as const) : ("desc" as const),
      ...(place ? { location: place } : {}),
      ...(work ? { workplace: work } : {}),
      ...(position ? { position } : {}),
      ...(minScore ? { min_score: minScore } : {}),
      ...(isOpenMatch ? { open_match: true } : {}),
    },
  };
}

type Filters = ReturnType<typeof useJobFilters>;

function FilterBar({ filters }: { filters: Filters }) {
  const { t } = useTranslation();
  const { data: options } = useJobFilterOptions();
  const { change } = filters;
  const places = options?.locations ?? [];
  const counts = new Map(options?.positions.map(({ value, count }) => [value, count]));
  const isKnownPlace = !filters.place || places.some(({ value }) => value === filters.place);
  const scores = new Set([...SCORES.map(Number), ...(filters.minScore ? [filters.minScore] : [])]);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <SearchField
        label={t("discover.search")}
        value={filters.q}
        onChange={(q) => {
          change({ q });
        }}
        className="w-full sm:w-64"
      />
      <MultiSelect
        label={t("discover.status")}
        anyLabel={t("common.any")}
        values={filters.status}
        options={STATUSES.map((status) => ({
          value: status,
          label: t(`status.${status}`),
          icon: <JobStatusIcon status={status} />,
          ...(options ? { count: options.statuses[status] ?? 0 } : {}),
        }))}
        onChange={(status) => {
          change({ status });
        }}
      />
      <Select
        label={t("discover.field")}
        value={filters.position ?? ANY}
        isActive={Boolean(filters.position)}
        options={[
          { value: ANY, label: t("common.any") },
          ...POSITIONS.map((position) => ({
            value: position,
            label: t(`analytics.position.${position}`),
            ...(options ? { count: counts.get(position) ?? 0 } : {}),
          })),
        ]}
        onChange={(position) => {
          change({ field: position === ANY ? null : position });
        }}
        className="max-w-60"
      />
      <Select
        label={t("discover.place")}
        value={filters.place || ANY}
        isActive={Boolean(filters.place)}
        options={[
          { value: ANY, label: t("common.any") },
          ...(isKnownPlace ? [] : [{ value: filters.place, label: filters.place }]),
          ...places.map(({ value, count }) => ({ value, label: value, count })),
        ]}
        onChange={(place) => {
          change({ location: place === ANY ? null : place });
        }}
        className="max-w-60"
      />
      <Select
        label={t("discover.work")}
        value={filters.work ?? ANY}
        isActive={Boolean(filters.work)}
        options={[
          { value: ANY, label: t("common.any") },
          ...WORK.map((work) => ({ value: work, label: t(`work.${work}`) })),
        ]}
        onChange={(work) => {
          change({ work: work === ANY ? null : work });
        }}
      />
      <Select
        label={t("discover.minScore")}
        value={filters.minScore ? String(filters.minScore) : ANY}
        isActive={Boolean(filters.minScore)}
        options={[
          { value: ANY, label: t("common.any") },
          ...[...scores]
            .sort((a, b) => b - a)
            .map((score) => ({ value: String(score), label: filters.minScoreLabel(score) })),
        ]}
        onChange={(score) => {
          change({ min_score: score === ANY ? null : score });
        }}
      />
      {filters.isOpenMatch && (
        <Button
          aria-label={t("discover.removeOpenMatches")}
          title={t("discover.openMatchesHint")}
          className="border-accent px-2.5 hover:border-accent"
          onClick={() => {
            change({ match: null });
          }}
        >
          {t("discover.openMatches")}
          <X className="text-muted" aria-hidden />
        </Button>
      )}
      {filters.isFiltered && (
        <Button variant="ghost" onClick={filters.clear}>
          {t("common.clear")}
        </Button>
      )}
      <Select
        label={t("common.sortBy")}
        value={filters.sort}
        options={SORTS.map((sort) => ({ value: sort, label: t(`discover.sort.${sort}`) }))}
        onChange={(sort) => {
          change({ sort: sort === "score" ? null : sort });
        }}
        className="xl:ml-auto"
      />
    </div>
  );
}

function FoundAt({ job }: { job: JobSummary }) {
  const { t } = useTranslation();
  if (!job.found_at) return t("common.notRecorded");
  return <RelativeTime at={job.found_at} />;
}

function JobTable({ jobs }: { jobs: JobSummary[] }) {
  const { t } = useTranslation();
  const head = "px-3 py-2 font-normal whitespace-nowrap first:pl-4 last:pr-4";
  const cell = "px-3 py-2.5 align-middle first:pl-4 last:pr-4";
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">{t("nav.discover")}</caption>
      <thead className="border-b text-left text-muted">
        <tr>
          <th className={cn(head, "whitespace-normal")}>{t("match.label")}</th>
          <th className={head}>{t("discover.position")}</th>
          <th className={head}>{t("discover.location")}</th>
          <th className={head}>{t("discover.commute")}</th>
          <th className={cn(head, "hidden text-right xl:table-cell")}>{t("discover.hours")}</th>
          <th className={head}>{t("discover.status")}</th>
          <th className={cn(head, "text-right")}>{t("discover.found")}</th>
        </tr>
      </thead>
      <tbody className="divide-y">
        {jobs.map((job) => (
          <tr key={job.id} className="relative transition-colors duration-150 hover:bg-hover">
            <td className={cell}>
              <Score match={job.match} />
            </td>
            <td className={cn(cell, "w-1/3")}>
              <JobLink id={job.id} title={job.title} isRow />
              <span className="flex flex-wrap gap-x-4 text-muted">
                {job.company || t("common.noCompany")}
                <EligibilityLabel eligibility={job.match?.eligibility} />
                <ListingNotes job={job} />
              </span>
            </td>
            <td className={cn(cell, "text-muted xl:min-w-40")}>{job.location || <Unknown />}</td>
            <td className={cn(cell, "xl:whitespace-nowrap")}>
              <CommuteText job={job} />
            </td>
            <td className={cn(cell, "hidden text-right whitespace-nowrap xl:table-cell")}>
              {job.weekly_hours === null ? <Unknown /> : <Hours count={job.weekly_hours} />}
            </td>
            <td className={cell}>
              <JobStatusLabel status={job.application ?? job.status} />
            </td>
            <td className={cn(cell, "text-right whitespace-nowrap text-muted")}>
              <FoundAt job={job} />
              <span className="hidden xl:block">
                <SourceName source={job.source} />
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Hours({ count }: { count: number }) {
  const { t } = useTranslation();
  return t("common.hoursShort", { count });
}

function JobCards({ jobs }: { jobs: JobSummary[] }) {
  const { t } = useTranslation();
  return (
    <ul className="divide-y">
      {jobs.map((job) => (
        <li
          key={job.id}
          className="relative px-4 py-3 transition-colors duration-150 hover:bg-hover"
        >
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <JobLink id={job.id} title={job.title} isRow />
              <p className="text-sm text-muted">{job.company || t("common.noCompany")}</p>
            </div>
            <Score match={job.match} className="shrink-0" />
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
            <EligibilityLabel eligibility={job.match?.eligibility} />
            <ListingNotes job={job} />
            <JobStatusLabel status={job.application ?? job.status} />
            <span className="text-muted">{job.location || <Unknown />}</span>
            {job.workplace !== "remote" && job.commute && <CommuteText job={job} />}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function Component() {
  const { t } = useTranslation();
  const isWide = useIsWide();
  const filters = useJobFilters();
  const { data, error, refetch, isPlaceholderData } = useJobs(filters.query);

  return (
    <Page>
      <SearchPanel />
      <FilterBar filters={filters} />
      <p className="text-sm text-muted" aria-live="polite">
        {data ? t("discover.count", { count: data.total }) : " "}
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
            <SkeletonRows count={8} />
          </Loading>
        ) : data.items.length > 0 ? (
          <>
            {isWide ? <JobTable jobs={data.items} /> : <JobCards jobs={data.items} />}
            <div className="border-t empty:hidden">
              <Pagination
                page={data.page}
                pages={data.pages}
                onChange={(page) => {
                  filters.change({ page: String(page) });
                }}
              />
            </div>
          </>
        ) : filters.isFiltered || data.total > 0 ? (
          <EmptyState
            icon={SearchX}
            title={t("discover.noMatch")}
            hint={t("discover.noMatchHint")}
            action={<Button onClick={filters.clear}>{t("common.clear")}</Button>}
          />
        ) : (
          <EmptyState icon={Compass} title={t("discover.empty")} hint={t("discover.emptyHint")} />
        )}
      </div>
    </Page>
  );
}
