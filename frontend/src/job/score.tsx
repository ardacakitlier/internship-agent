import { useTranslation } from "react-i18next";
import type { Match } from "@/api/client";
import { Meter } from "@/components/ui/meter";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

/** The API decides what counts as strong. The number says it too, so the colour is only a help. */
const FILL: Record<Match["level"], string> = {
  strong: "bg-accent",
  good: "bg-muted",
  weak: "bg-border-strong",
};

export function ScoreMeter({ match, className }: { match: Match; className?: string }) {
  const { t } = useTranslation();
  return (
    <Meter
      label={`${t("match.label")}: ${t(`match.${match.level}`)}`}
      value={match.score}
      max={100}
      className={className}
      fillClassName={FILL[match.level]}
    />
  );
}

export function Score({ match, className }: { match: Match | null; className?: string }) {
  const { t } = useTranslation();
  const format = useFormat();
  if (!match) {
    return (
      <span title={t("match.none")} className={cn("font-mono text-sm text-muted", className)}>
        <span aria-hidden>–</span>
        <span className="sr-only">{t("match.none")}</span>
      </span>
    );
  }
  return (
    <span
      title={t(`match.${match.level}`)}
      className={cn("inline-flex items-center gap-2.5", className)}
    >
      <span className="w-6 text-right font-mono text-sm font-medium tabular-nums">
        {format.number(match.score)}
      </span>
      <ScoreMeter match={match} className="w-10" />
    </span>
  );
}
