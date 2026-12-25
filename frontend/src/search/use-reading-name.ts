import { useTranslation } from "react-i18next";
import type { Reading } from "@/api/client";

/** Companies and services have names. Only the student's own inbox needs words. */
export function useReadingName(): (reading: Reading) => string {
  const { t } = useTranslation();
  return ({ provider, name }) =>
    provider === "email alerts" ? t("settings.integration.job_alerts") : name;
}
