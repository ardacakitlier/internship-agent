import { CircleQuestionMark, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";

export function NotFound() {
  const { t } = useTranslation();
  return (
    <EmptyState
      icon={CircleQuestionMark}
      title={t("notFound.title")}
      hint={t("notFound.hint")}
      className="py-28"
      action={
        <Button asChild>
          <Link to="/">{t("notFound.back")}</Link>
        </Button>
      }
    />
  );
}

/** A mistake in the code of one page. The navigation around it keeps working. */
export function Crash() {
  const { t } = useTranslation();
  return (
    <div role="alert">
      <EmptyState
        icon={TriangleAlert}
        title={t("errors.crash")}
        hint={t("errors.crashHint")}
        className="py-28"
        action={
          <Button
            onClick={() => {
              window.location.reload();
            }}
          >
            {t("common.retry")}
          </Button>
        }
      />
    </div>
  );
}
