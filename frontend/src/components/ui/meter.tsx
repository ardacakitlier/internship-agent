import { cn } from "@/lib/cn";

interface Props {
  value: number;
  max: number;
  className?: string;
  fillClassName?: string;
}

/** Only a picture. The number always stands next to it, and must not be read out twice. */
export function Meter({ value, max, className, fillClassName }: Props) {
  const share = max > 0 ? Math.min(1, value / max) : 0;
  return (
    <span
      aria-hidden
      className={cn("block h-1 overflow-hidden rounded-full bg-selected", className)}
    >
      <span
        className={cn("block h-full rounded-full bg-accent", fillClassName)}
        style={{ width: `${share * 100}%` }}
      />
    </span>
  );
}
