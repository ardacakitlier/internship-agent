import { useTranslation } from "react-i18next";
import type { JobSummary } from "@/api/client";

/** 'greenhouse' and 'linkedin alert' as the names people know. */
const SOURCE_NAMES: Record<string, string> = {
  adzuna: "Adzuna",
  amazon: "Amazon",
  ashby: "Ashby",
  greenhouse: "Greenhouse",
  lever: "Lever",
  linkedin: "LinkedIn",
  microsoft: "Microsoft",
  smartrecruiters: "SmartRecruiters",
  successfactors: "SuccessFactors",
  workable: "Workable",
};

export function SourceName({ source }: { source: string }) {
  const { t } = useTranslation();
  const site = source.replace(/ alert$/, "");
  const name = SOURCE_NAMES[site.toLowerCase()] ?? site;
  return site === source ? name : t("source.alert", { site: name });
}

export function Unknown() {
  const { t } = useTranslation();
  return <span className="font-normal text-muted">{t("common.unknown")}</span>;
}

/** For what an older version of the program did not keep. */
export function NotRecorded() {
  const { t } = useTranslation();
  return <span className="font-normal text-muted">{t("common.notRecorded")}</span>;
}

export function WorkText({ job }: { job: Pick<JobSummary, "workplace" | "office_days"> }) {
  const { t } = useTranslation();
  if (job.office_days !== null) return t("work.hybridDays", { count: job.office_days });
  return t(`work.${job.workplace}`);
}

/** A trip to the city centre only stands in for a missing address, and must look that way. */
export function CommuteText({ job }: { job: Pick<JobSummary, "commute" | "workplace"> }) {
  const { t } = useTranslation();
  if (job.workplace === "remote") return t("work.remote");
  if (!job.commute) return <Unknown />;
  const { minutes, is_exact } = job.commute;
  if (is_exact) return t("common.minutes", { count: minutes });
  return (
    <span title={t("job.commuteCentre", { minutes })} className="text-muted">
      {t("job.commuteCentreShort", { minutes })}
    </span>
  );
}

type Commute = NonNullable<JobSummary["commute"]>;

export function WeeklyTravel({ commute }: { commute: Commute }) {
  const { t } = useTranslation();
  const { weekly_hours: hours, is_at_least: isAtLeast } = commute;
  if (hours === null) return null;
  return t(isAtLeast ? "commute.weekAtLeast" : "commute.week", { hours });
}
