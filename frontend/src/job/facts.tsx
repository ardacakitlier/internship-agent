import { useTranslation } from "react-i18next";
import type { JobSummary } from "@/api/client";

/** 'greenhouse' and 'linkedin alert' as the names people know. */
const SOURCE_NAMES: Record<string, string> = {
  adzuna: "Adzuna",
  ashby: "Ashby",
  greenhouse: "Greenhouse",
  lever: "Lever",
  linkedin: "LinkedIn",
  smartrecruiters: "SmartRecruiters",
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

/** A trip to the city centre only stands in for a missing address, and must look that way. */
export function CommuteText({ job }: { job: Pick<JobSummary, "commute" | "is_remote"> }) {
  const { t } = useTranslation();
  if (job.is_remote) return t("job.remote");
  if (!job.commute) return <Unknown />;
  const { minutes, is_exact } = job.commute;
  if (is_exact) return t("common.minutes", { count: minutes });
  return (
    <span title={t("job.commuteCentre", { minutes })} className="text-muted">
      {t("job.commuteCentreShort", { minutes })}
    </span>
  );
}
