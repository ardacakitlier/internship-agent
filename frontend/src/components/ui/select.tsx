import { Check, ChevronDown } from "lucide-react";
import { Select as Radix } from "radix-ui";
import { cn } from "@/lib/cn";

export interface Option {
  value: string;
  label: string;
  /** How many listings have this value. */
  count?: number;
}

interface Props {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
  /** Marks a filter that is in use. */
  isActive?: boolean;
  className?: string;
}

/** The label stays visible inside the control, so a row of filters needs no second line. */
export function Select({ label, value, options, onChange, isActive = false, className }: Props) {
  return (
    <Radix.Root value={value} onValueChange={onChange}>
      <Radix.Trigger
        aria-label={`${label}: ${options.find((one) => one.value === value)?.label ?? ""}`}
        className={cn(
          "flex h-8 pointer-coarse:h-10 min-w-0 items-center gap-2 rounded-md border bg-card px-2.5 text-sm transition-colors duration-150 hover:border-border-strong hover:bg-hover",
          isActive && "border-accent hover:border-accent",
          className,
        )}
      >
        <span className="shrink-0 text-muted">{label}</span>
        <span className="min-w-0 truncate font-medium">
          <Radix.Value />
        </span>
        <Radix.Icon asChild>
          <ChevronDown className="ml-auto size-3.5 shrink-0 text-muted" aria-hidden />
        </Radix.Icon>
      </Radix.Trigger>
      <Radix.Portal>
        <Radix.Content
          position="popper"
          sideOffset={4}
          collisionPadding={8}
          className="z-60 max-h-(--radix-select-content-available-height) max-w-80 min-w-(--radix-select-trigger-width) animate-fade-in overflow-hidden rounded-lg border bg-overlay shadow-overlay"
        >
          <Radix.Viewport className="p-1">
            {options.map((option) => (
              <Radix.Item
                key={option.value}
                value={option.value}
                className="flex h-8 pointer-coarse:h-10 cursor-pointer items-center gap-2 rounded-md px-2 text-sm outline-none select-none data-highlighted:bg-hover"
              >
                <span className="flex size-3.5 shrink-0">
                  <Radix.ItemIndicator>
                    <Check className="size-3.5 text-accent-text" aria-hidden />
                  </Radix.ItemIndicator>
                </span>
                <span className="min-w-0 truncate">
                  <Radix.ItemText>{option.label}</Radix.ItemText>
                </span>
                {option.count !== undefined && (
                  <span className="ml-auto pl-3 font-mono text-xs text-muted">{option.count}</span>
                )}
              </Radix.Item>
            ))}
          </Radix.Viewport>
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  );
}
