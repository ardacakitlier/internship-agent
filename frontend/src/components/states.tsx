import { type LucideIcon, RefreshCw, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "@/api/client";
import { cn } from "@/lib/cn";
import { Button } from "./ui/button";

const KNOWN_ERRORS = [
  "offline",
  "profile_missing",
  "profile_invalid",
  "cv_details_invalid",
  "job_not_found",
  "database_unavailable",
  "invalid_request",
  "other_site",
  "demo_only",
  "search_running",
  "search_too_soon",
] as const;

/** What went wrong and what helps, for every problem that the API can name. */
export function useErrorText(): (error: Error) => string {
  const { t } = useTranslation();
  return (error) => {
    const code = error instanceof ApiError ? error.code : "unknown";
    return t(`errors.${KNOWN_ERRORS.find((one) => one === code) ?? "unknown"}`);
  };
}

interface EmptyProps {
  icon?: LucideIcon;
  title: string;
  hint?: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({ icon: Icon, title, hint, action, className }: EmptyProps) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-14 text-center", className)}>
      {Icon && <Icon className="mb-3 size-5 text-muted" aria-hidden />}
      <p className="font-medium">{title}</p>
      {hint && <p className="mt-1 max-w-sm text-sm text-muted">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

interface ErrorProps {
  error: Error;
  onRetry: () => void;
  className?: string;
}

export function ErrorState({ error, onRetry, className }: ErrorProps) {
  const { t } = useTranslation();
  const textOf = useErrorText();
  return (
    <div
      role="alert"
      className={cn("flex flex-col items-center px-6 py-14 text-center", className)}
    >
      <TriangleAlert className="mb-3 size-5 text-error" aria-hidden />
      <p className="font-medium">{t("errors.title")}</p>
      <p className="mt-1 max-w-md text-sm text-muted">{textOf(error)}</p>
      <Button className="mt-4" onClick={onRetry}>
        <RefreshCw aria-hidden />
        {t("common.retry")}
      </Button>
    </div>
  );
}

/** Tells screen readers that something is on its way. The shapes around it are only visual. */
export function Loading({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <div role="status">
      <span className="sr-only">{t("app.loading")}</span>
      {children}
    </div>
  );
}
