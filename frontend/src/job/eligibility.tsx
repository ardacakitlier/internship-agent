import { useId } from "react";
import {
  Check,
  CircleCheck,
  CircleHelp,
  CircleQuestionMark,
  CircleX,
  Info,
  type LucideIcon,
  Minus,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import type { JobDetail, Match } from "@/api/client";
import { cn } from "@/lib/cn";

export type Eligibility = NonNullable<Match["eligibility"]>;
type Requirement = NonNullable<JobDetail["requirements"]>[number];
type GroupName = "unmet" | "unclear" | "met" | "optional" | "info";

/** Shape and words tell them apart. The colour only repeats it. */
const LOOKS: Record<Eligibility, { icon: LucideIcon; color: string }> = {
  eligible: { icon: CircleCheck, color: "text-success" },
  conditional: { icon: CircleQuestionMark, color: "text-warning" },
  not_eligible: { icon: CircleX, color: "text-error" },
  unknown: { icon: CircleHelp, color: "text-muted" },
};

interface LabelProps {
  eligibility: Eligibility | null | undefined;
  /** Where there is no room for words. They stay in the tooltip and for screen readers. */
  isIconOnly?: boolean;
  className?: string;
}

/** Whether the student may apply. The score says nothing about that. */
export function EligibilityLabel({ eligibility, isIconOnly, className }: LabelProps) {
  const { t } = useTranslation();
  if (!eligibility) return null;
  const { icon: Icon, color } = LOOKS[eligibility];
  const name = t(`eligibility.${eligibility}`);
  return (
    <span
      title={isIconOnly ? name : t(`eligibility.${eligibility}Hint`)}
      className={cn("inline-flex items-center gap-1.5 text-sm whitespace-nowrap", className)}
    >
      <Icon className={cn("size-3.5 shrink-0", color)} aria-hidden />
      <span className={cn(isIconOnly && "sr-only")}>{name}</span>
    </span>
  );
}

const GROUPS: Record<GroupName, { icon: LucideIcon; color: string }> = {
  unmet: { icon: X, color: "text-error" },
  unclear: { icon: CircleQuestionMark, color: "text-warning" },
  met: { icon: Check, color: "text-success" },
  optional: { icon: Minus, color: "text-muted" },
  info: { icon: Info, color: "text-muted" },
};

function groupOf({ state, is_optional: isOptional }: Requirement): GroupName {
  if (isOptional) return "optional";
  return state === "not_stated" ? "unclear" : state;
}

function iconOf(name: GroupName, state: Requirement["state"]) {
  // A wish that the student fulfils is worth seeing. One that is not fulfilled is no fault.
  return name === "optional" && state === "met" ? GROUPS.met : GROUPS[name];
}

/** What the listing demands, what the student has, and the sentence that says so. */
export function Requirements({ needs }: { needs: Requirement[] }) {
  const { t, i18n } = useTranslation();
  const id = useId();
  const language = i18n.resolvedLanguage === "tr" ? "tr" : "en";
  const groups = (Object.keys(GROUPS) as GroupName[])
    .map((name) => ({ name, items: needs.filter((need) => groupOf(need) === name) }))
    .filter(({ items }) => items.length > 0);
  return (
    <div className="space-y-4">
      {groups.map(({ name, items }) => (
        <div key={name}>
          <h4 id={`${id}-${name}`} className="mb-1.5 text-sm text-muted">
            {t(`requirements.${name}`)}
          </h4>
          <ul aria-labelledby={`${id}-${name}`} className="space-y-2">
            {items.map(({ state, text, quote }, index) => {
              const { icon: Icon, color } = iconOf(name, state);
              const isRepeated = quote !== null && quote === items[index - 1]?.quote;
              return (
                <li key={index} className="flex gap-2 text-sm">
                  <Icon className={cn("mt-0.5 size-4 shrink-0", color)} aria-hidden />
                  <span className="min-w-0 wrap-anywhere">
                    {text[language]}
                    {quote && !isRepeated && <q className="block text-xs text-muted">{quote}</q>}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );
}
