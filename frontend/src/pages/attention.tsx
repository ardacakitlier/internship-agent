import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Overview } from "@/api/client";
import { Panel } from "@/components/panel";
import { JobStatusIcon } from "@/job/status";

/** The most pressing first: an email that may have left comes before everything else. */
const ORDER = ["unconfirmed", "replies", "failed", "draft", "offered"] as const;

/** What only the student can move on. Every part leads to its list, and nothing is sent here. */
export function Attention({ counts }: { counts: Overview["attention"] }) {
  const { t } = useTranslation();
  const waiting = ORDER.filter((state) => counts[state] > 0);
  if (waiting.length === 0) return null;
  return (
    <Panel title={t("attention.title")} hint={t("attention.hint")}>
      <ul className="flex flex-wrap gap-px bg-border">
        {waiting.map((state) => (
          <li key={state} className="min-w-0 grow basis-56 bg-card">
            <Link
              to={`/applications?${state === "replies" ? "group=open_reply" : `state=${state}`}`}
              className="flex h-full gap-2.5 px-4 py-3 text-sm transition-colors duration-150 hover:bg-hover focus-visible:-outline-offset-2"
            >
              <JobStatusIcon
                status={state === "replies" ? "answered" : state}
                className="mt-0.5 size-4"
              />
              <span className="min-w-0">
                <span className="block font-medium">
                  {t(`attention.${state}`, { count: counts[state] })}
                </span>
                <span className="block text-muted">{t(`attention.${state}Hint`)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
