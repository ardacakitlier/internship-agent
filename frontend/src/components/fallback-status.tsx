import { CircleCheck, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { Fallback } from "@/api/client";

/** Says when free rules or the letter template stand in for the AI, and until when. */
export function FallbackStatus({ fallback }: { fallback: Fallback }) {
  const { t } = useTranslation();
  if (!fallback.is_on) {
    return (
      <p className="flex gap-2 text-sm">
        <CircleCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
        {t("fallback.off")}
      </p>
    );
  }
  return (
    <div className="flex gap-2 text-sm">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <div className="min-w-0 space-y-1">
        <p className="font-medium">{t("fallback.title")}</p>
        {fallback.assessments && (
          <p className="text-muted">{t(`fallback.assessments_${fallback.assessments}`)}</p>
        )}
        {fallback.letters && (
          <p className="text-muted">{t(`fallback.letters_${fallback.letters}`)}</p>
        )}
        {fallback.problem && (
          <p className="text-muted wrap-anywhere">
            {t("fallback.problem", { problem: t(`aiProblem.${fallback.problem}`) })}
          </p>
        )}
      </div>
    </div>
  );
}
