import { ExternalLink, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { PlannedInterview } from "@/api/client";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

type Clash = PlannedInterview["clashes"][number];

/** The profile may give no name for a class. Everything else always has one. */
export const useClashes = () => {
  const { t } = useTranslation();
  return (clashes: Clash[]) => {
    const names = clashes.map(
      ({ title, start, end }) => `${title || t("calendar.kind.class")} (${start}–${end})`,
    );
    return t("calendar.clash", { what: names.join(", ") });
  };
};

/** What takes place at the same time. The API found it, and the student decides. */
export function Clashes({ clashes, className }: { clashes: Clash[]; className?: string }) {
  const describe = useClashes();
  if (clashes.length === 0) return null;
  return (
    <p className={cn("flex gap-1.5 text-sm wrap-anywhere", className)}>
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <span className="min-w-0">{describe(clashes)}</span>
    </p>
  );
}

function Outside({ href, children }: { href: string; children: string }) {
  const { t } = useTranslation();
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="inline-flex items-center gap-1 font-medium text-accent-text underline-offset-4 hover:underline"
    >
      {children}
      <ExternalLink className="size-3.5" aria-hidden />
      <span className="sr-only">({t("common.newTab")})</span>
    </a>
  );
}

/** When and where, for every page that shows an interview. */
export function InterviewFacts({ interview }: { interview: PlannedInterview }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { day, start, end, place, link, google_link: google, clashes } = interview;
  const { travel_minutes: minutes, leave_at: time } = interview;
  return (
    <div className="space-y-1.5 text-sm">
      <p className="font-medium">
        {format.weekDay(day)}, {start}–{end}
      </p>
      {place && place !== link && <p className="text-muted wrap-anywhere">{place}</p>}
      {minutes !== null && time !== null && <p>{t("calendar.leaveHome", { time, minutes })}</p>}
      <Clashes clashes={clashes} />
      <p className="flex flex-wrap gap-x-4 gap-y-1">
        {link && <Outside href={link}>{t("calendar.join")}</Outside>}
        <Outside href={google}>{t("calendar.google")}</Outside>
      </p>
    </div>
  );
}
