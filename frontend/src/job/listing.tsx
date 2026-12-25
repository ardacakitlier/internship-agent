import { CalendarClock, CircleOff, GraduationCap, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { JobSummary } from "@/api/client";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

interface NoteProps {
  icon: LucideIcon;
  color: string;
  text: string;
  hint?: string;
}

function Note({ icon: Icon, color, text, hint }: NoteProps) {
  return (
    <span title={hint} className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap">
      <Icon className={cn("size-3.5 shrink-0", color)} aria-hidden />
      {text}
    </span>
  );
}

/** What the listing says about itself: whether it is still open, until when, and for whom. */
export function ListingNotes({
  job,
}: {
  job: Pick<JobSummary, "listing" | "closes_on" | "beginners">;
}) {
  const { t } = useTranslation();
  const format = useFormat();
  const { listing, closes_on: closesOn, beginners } = job;
  return (
    <>
      {listing !== "listed" ? (
        <Note
          icon={CircleOff}
          color="text-error"
          text={t(`listing.${listing}`)}
          hint={t(`listing.${listing}Hint`)}
        />
      ) : (
        closesOn && (
          <Note
            icon={CalendarClock}
            color="text-muted"
            text={t("listing.until", { day: format.day(closesOn) })}
          />
        )
      )}
      {beginners && (
        <Note
          icon={GraduationCap}
          color="text-success"
          text={t(`listing.${beginners}`)}
          hint={t(`listing.${beginners}Hint`)}
        />
      )}
    </>
  );
}
