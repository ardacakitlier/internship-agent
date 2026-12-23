import { cn } from "@/lib/cn";

interface Props {
  /** What is measured, together with its value: 'Readings today: 7 of 10 used'. */
  label: string;
  value: number;
  max: number;
  className?: string;
  fillClassName?: string;
}

export function Meter({ label, value, max, className, fillClassName }: Props) {
  const share = max > 0 ? Math.min(1, value / max) : 0;
  return (
    <span
      role="meter"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={max}
      className={cn("block h-1 overflow-hidden rounded-full bg-selected", className)}
    >
      <span
        className={cn("block h-full rounded-full bg-accent", fillClassName)}
        style={{ width: `${share * 100}%` }}
      />
    </span>
  );
}
