import { ChevronDown, LoaderCircle, Search, TriangleAlert } from "lucide-react";
import { type ReactNode, useId, useState } from "react";
import { useTranslation } from "react-i18next";
import type { FinishedSearch, SearchProgress, SearchView } from "@/api/client";
import { useSearch, useStartSearch } from "@/api/queries";
import { RelativeTime } from "@/components/relative-time";
import { useErrorText } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Meter } from "@/components/ui/meter";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { SearchDetails } from "./search-details";
import { useReadingName } from "./use-reading-name";

function Warning({ children }: { children: ReactNode }) {
  return (
    <p className="flex gap-2">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

function Running({ progress }: { progress: SearchProgress }) {
  const { t } = useTranslation();
  const { readings, total, stage } = progress;
  const found = readings.reduce((sum, { listings }) => sum + listings, 0);
  const newest = readings.at(-1);
  const nameOf = useReadingName();
  return (
    <div>
      <p className="flex flex-wrap justify-between gap-x-4">
        <span className="font-medium" aria-live="polite">
          {t(`search.stage.${stage}`)}
        </span>
        <span className="text-muted">
          {t("search.sourcesDone", { done: readings.length, count: total })}
        </span>
      </p>
      <div
        role="progressbar"
        aria-label={t("search.progress")}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={readings.length}
        className="my-1.5"
      >
        <Meter value={readings.length} max={total} />
      </div>
      <p className="text-muted">
        {t("search.foundSoFar", { count: found })}
        {newest && ` ${t("search.newest", { name: nameOf(newest) })}`}
      </p>
    </div>
  );
}

/** What the last search brought. Searches of older versions did not count everything. */
function Counts({ search }: { search: FinishedSearch }) {
  const { t } = useTranslation();
  const format = useFormat();
  const counts = (["listings", "new", "known", "suitable"] as const).flatMap((name) => {
    const count = search[name];
    return count === null ? [] : [{ name, count }];
  });
  return (
    <dl className="flex flex-wrap gap-x-5 gap-y-0.5">
      {counts.map(({ name, count }) => (
        <div key={name} title={t(`search.${name}Hint`)} className="flex flex-row-reverse gap-1.5">
          <dt className="text-muted">{t(`search.${name}`)}</dt>
          <dd className="font-medium tabular-nums">{format.number(count)}</dd>
        </div>
      ))}
    </dl>
  );
}

function LastSearch({ view }: { view: SearchView }) {
  const { t } = useTranslation();
  const last = view.history[0];
  if (!last) {
    return view.sources === null ? null : (
      <p className="text-muted">{t("search.never", { count: view.sources })}</p>
    );
  }
  return (
    <div>
      <p className="mb-0.5">
        <span className="text-muted">{t("search.last")}</span>{" "}
        <RelativeTime at={last.finished_at} className="font-medium" />
      </p>
      <Counts search={last} />
      {last.failed_sources > 0 && (
        <p className="mt-0.5 text-warning">
          {t("search.failedSources", { count: last.failed_sources })}
        </p>
      )}
    </div>
  );
}

/** Why the button does not work now. While a search runs, the progress says it. */
function Blocked({ view }: { view: SearchView }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { blocked, next_at: next } = view;
  if (blocked === "pause" && next) {
    return <p className="text-muted">{t("search.pause", { time: format.time(next) })}</p>;
  }
  if (blocked === "demo" || blocked === "profile") {
    return <p className="text-muted">{t(`search.blocked.${blocked}`)}</p>;
  }
  return null;
}

/** Starts the free search for listings, and shows how it goes and how the last ones went. */
export function SearchPanel() {
  const { t } = useTranslation();
  const errorText = useErrorText();
  const { data: view, error } = useSearch();
  const start = useStartSearch();
  const [isOpen, setIsOpen] = useState(false);
  const details = useId();
  // The page below already says what is wrong when nothing answers.
  if (!view) return error ? null : <Skeleton className="h-18 w-full rounded-lg" />;
  const { progress } = view;
  const isRunning = progress?.is_running ?? false;
  const problem = progress?.stage === "offline" || progress?.stage === "failed" ? progress : null;
  return (
    <section aria-label={t("search.title")} className="rounded-lg border bg-card text-sm">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3 px-4 py-3">
        <Button
          variant={isRunning ? "secondary" : "primary"}
          className={cn(isRunning && "disabled:opacity-100")}
          disabled={view.blocked !== null || start.isPending}
          onClick={() => {
            start.mutate();
          }}
        >
          {isRunning || start.isPending ? (
            <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden />
          ) : (
            <Search aria-hidden />
          )}
          {t(isRunning ? "search.running" : "search.start")}
        </Button>
        <div className="min-w-0 grow basis-64 space-y-1">
          {isRunning && progress ? (
            <Running progress={progress} />
          ) : (
            <>
              {problem && <Warning>{t(`search.stage.${problem.stage}`)}</Warning>}
              <LastSearch view={view} />
              <Blocked view={view} />
            </>
          )}
          {start.error && !isRunning && (
            <div role="alert">
              <Warning>{errorText(start.error)}</Warning>
            </div>
          )}
        </div>
        <Button
          variant="ghost"
          aria-expanded={isOpen}
          aria-controls={details}
          onClick={() => {
            setIsOpen(!isOpen);
          }}
        >
          {t("search.details")}
          <ChevronDown
            className={cn("transition-transform duration-150", isOpen && "rotate-180")}
            aria-hidden
          />
        </Button>
      </div>
      <div id={details} hidden={!isOpen} className="border-t">
        {isOpen && <SearchDetails view={view} />}
      </div>
    </section>
  );
}
