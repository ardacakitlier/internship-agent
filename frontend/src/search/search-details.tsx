import { TriangleAlert } from "lucide-react";
import { type ReactNode, useId } from "react";
import { useTranslation } from "react-i18next";
import type { FinishedSearch, Reading, SearchView } from "@/api/client";
import { SourceName } from "@/job/facts";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { useReadingName } from "./use-reading-name";

function Part({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="min-w-0 px-4 py-4">
      <h2 id={id} className="mb-3 font-medium">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Every company and service that was read: first the ones with a problem, then what they had. */
function Sources({ readings }: { readings: Reading[] }) {
  const { t } = useTranslation();
  const format = useFormat();
  const nameOf = useReadingName();
  const byName = (one: Reading, other: Reading) => nameOf(one).localeCompare(nameOf(other));
  const failed = readings.filter(({ problem }) => problem !== null).sort(byName);
  const read = readings.filter(({ problem }) => problem === null);
  const withListings = read.filter(({ listings }) => listings > 0).sort(byName);
  const others = read.filter(({ listings }) => listings === 0).sort(byName);
  return (
    <div className="space-y-4">
      {failed.length > 0 && (
        <ul className="space-y-1.5">
          {failed.map((reading) => (
            <li key={`${reading.provider} ${reading.name}`} className="flex gap-2">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
              <span className="min-w-0">
                <span className="font-medium">{nameOf(reading)}</span>{" "}
                {reading.name.toLowerCase() !== reading.provider && (
                  <span className="text-muted">
                    (<SourceName source={reading.provider} />)
                  </span>
                )}
                {reading.problem && (
                  <span className="block text-muted">{t(`search.problem.${reading.problem}`)}</span>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
      {withListings.length > 0 && (
        <div>
          <p className="mb-1.5 text-muted">{t("search.withListings")}</p>
          <ul className="flex flex-wrap gap-x-5 gap-y-1">
            {withListings.map((reading) => (
              <li key={`${reading.provider} ${reading.name}`}>
                {nameOf(reading)}{" "}
                <span className="font-medium tabular-nums">{format.number(reading.listings)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {others.length > 0 && (
        <div>
          <p className="mb-1.5 text-muted">{t("search.withoutListings")}</p>
          <p className="max-w-prose">{others.map(nameOf).join(", ")}</p>
        </div>
      )}
    </div>
  );
}

function History({ searches }: { searches: FinishedSearch[] }) {
  const { t } = useTranslation();
  const format = useFormat();
  const head = "sticky top-0 bg-card px-2 py-1.5 font-normal first:pl-0 last:pr-0";
  const cell = "px-2 py-2 align-top first:pl-0 last:pr-0";
  const columns = ["listings", "new", "known", "suitable"] as const;
  return (
    <div
      className="max-h-80 overflow-y-auto"
      tabIndex={0}
      role="group"
      aria-label={t("search.history")}
    >
      <table className="w-full max-sm:text-xs">
        <thead className="text-left text-muted">
          <tr>
            <th className={head}>{t("search.when")}</th>
            {columns.map((name) => (
              <th key={name} title={t(`search.${name}Hint`)} className={cn(head, "text-right")}>
                {t(`search.column.${name}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y border-t">
          {searches.map((search) => (
            <tr key={search.id}>
              <td className={cell}>
                <time dateTime={search.finished_at}>{format.dateTime(search.finished_at)}</time>
                {search.origin && (
                  <span className="block text-muted">{t(`search.origin.${search.origin}`)}</span>
                )}
                {search.failed_sources > 0 && (
                  <span className="block text-warning">
                    {t("search.failedSources", { count: search.failed_sources })}
                  </span>
                )}
              </td>
              {columns.map((name) => {
                const count = search[name];
                return (
                  <td key={name} className={cn(cell, "text-right tabular-nums")}>
                    {count === null ? (
                      <span title={t("common.notRecorded")} className="text-muted">
                        <span aria-hidden>–</span>
                        <span className="sr-only">{t("common.notRecorded")}</span>
                      </span>
                    ) : (
                      format.number(count)
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SearchDetails({ view }: { view: SearchView }) {
  const { t } = useTranslation();
  const { progress, history } = view;
  // A search that reached nobody is not in the history, but its problems are worth seeing.
  const readings =
    progress && (progress.is_running || progress.stage !== "done")
      ? progress.readings
      : (history[0]?.readings ?? null);
  return (
    <>
      <div className="grid divide-y lg:grid-cols-2 lg:divide-x lg:divide-y-0">
        <Part
          title={
            readings
              ? t("search.sourcesRead", {
                  read: readings.filter(({ problem }) => problem === null).length,
                  count: readings.length,
                })
              : t("search.sources")
          }
        >
          {readings && readings.length > 0 ? (
            <Sources readings={readings} />
          ) : (
            <p className="text-muted">{t("search.sourcesUnknown")}</p>
          )}
        </Part>
        <Part title={t("search.history")}>
          {history.length > 0 ? (
            <History searches={history} />
          ) : (
            <p className="text-muted">{t("search.historyEmpty")}</p>
          )}
        </Part>
      </div>
      <p className="border-t px-4 py-3 text-muted">{t("search.note")}</p>
    </>
  );
}
