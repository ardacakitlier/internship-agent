import {
  CircleAlert,
  CircleCheck,
  CircleDashed,
  CircleDot,
  CircleSlash,
  Clock3,
  FilePen,
  FunnelX,
  type LucideIcon,
  MailQuestionMark,
  Undo2,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import type { ApplicationState, JobStatus } from "@/api/client";
import { cn } from "@/lib/cn";

export type AnyStatus = JobStatus | ApplicationState;

/** Shape and words tell the states apart. The colour only repeats it. */
const LOOKS: Record<AnyStatus, { icon: LucideIcon; color: string }> = {
  new: { icon: CircleDashed, color: "text-muted" },
  offered: { icon: CircleDot, color: "text-accent-text" },
  draft: { icon: FilePen, color: "text-accent-text" },
  sending: { icon: Clock3, color: "text-accent-text" },
  unconfirmed: { icon: MailQuestionMark, color: "text-warning" },
  failed: { icon: CircleAlert, color: "text-error" },
  applied: { icon: CircleCheck, color: "text-success" },
  cancelled: { icon: Undo2, color: "text-muted" },
  skipped: { icon: CircleSlash, color: "text-muted" },
  rejected: { icon: FunnelX, color: "text-muted" },
};

export function JobStatusIcon({ status, className }: { status: AnyStatus; className?: string }) {
  const { icon: Icon, color } = LOOKS[status];
  return <Icon className={cn("size-3.5 shrink-0", color, className)} aria-hidden />;
}

export function JobStatusLabel({ status, className }: { status: AnyStatus; className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      title={t(`statusHint.${status}`)}
      className={cn("inline-flex items-center gap-1.5 text-sm whitespace-nowrap", className)}
    >
      <JobStatusIcon status={status} />
      {t(`status.${status}`)}
    </span>
  );
}
