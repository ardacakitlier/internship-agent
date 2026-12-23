import { Check, ChevronDown } from "lucide-react";
import { DropdownMenu as Radix } from "radix-ui";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface MultiOption<T extends string> {
  value: T;
  label: string;
  icon?: ReactNode;
  count?: number;
}

interface Props<T extends string> {
  label: string;
  /** Shown when nothing is chosen. */
  anyLabel: string;
  values: T[];
  options: MultiOption<T>[];
  onChange: (values: T[]) => void;
}

export function MultiSelect<T extends string>(props: Props<T>) {
  const { label, anyLabel, values, options, onChange } = props;
  const chosen = options.filter((option) => values.includes(option.value));
  const summary = chosen.length === 0 ? anyLabel : chosen.map((option) => option.label).join(", ");

  function toggle(value: T) {
    onChange(values.includes(value) ? values.filter((one) => one !== value) : [...values, value]);
  }

  return (
    <Radix.Root>
      <Radix.Trigger
        className={cn(
          "flex h-8 pointer-coarse:h-10 max-w-full min-w-0 items-center gap-2 rounded-md border bg-card px-2.5 text-sm transition-colors duration-150 hover:border-border-strong hover:bg-hover",
          chosen.length > 0 && "border-accent hover:border-accent",
        )}
      >
        <span className="shrink-0 text-muted">{label}</span>{" "}
        <span className="min-w-0 truncate font-medium">{summary}</span>
        <ChevronDown className="ml-auto size-3.5 shrink-0 text-muted" aria-hidden />
      </Radix.Trigger>
      <Radix.Portal>
        <Radix.Content
          align="start"
          sideOffset={4}
          collisionPadding={8}
          className="z-60 min-w-52 animate-fade-in rounded-lg border bg-overlay p-1 shadow-overlay"
        >
          {options.map((option) => (
            <Radix.CheckboxItem
              key={option.value}
              checked={values.includes(option.value)}
              onCheckedChange={() => {
                toggle(option.value);
              }}
              // Several can be chosen without opening the list again.
              onSelect={(event) => {
                event.preventDefault();
              }}
              className="flex h-8 pointer-coarse:h-10 cursor-pointer items-center gap-2 rounded-md px-2 text-sm outline-none select-none data-highlighted:bg-hover"
            >
              <span className="flex size-3.5 shrink-0">
                <Radix.ItemIndicator>
                  <Check className="size-3.5 text-accent-text" aria-hidden />
                </Radix.ItemIndicator>
              </span>
              {option.icon}
              {option.label}
              {option.count !== undefined && (
                <span className="ml-auto pl-4 font-mono text-xs text-muted">{option.count}</span>
              )}
            </Radix.CheckboxItem>
          ))}
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  );
}
