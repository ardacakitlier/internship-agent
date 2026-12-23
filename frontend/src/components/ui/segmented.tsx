import { ToggleGroup } from "radix-ui";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface Choice<T extends string> {
  value: T;
  label: string;
  /** Shown instead of the label, which screen readers still get. */
  icon?: ReactNode;
}

interface Props<T extends string> {
  label: string;
  value: T;
  choices: Choice<T>[];
  onChange: (value: T) => void;
  isVertical?: boolean;
  className?: string;
}

/** One of a few choices, all visible. Arrow keys move between them. */
export function Segmented<T extends string>(props: Props<T>) {
  const { label, value, choices, onChange, isVertical = false, className } = props;
  return (
    <ToggleGroup.Root
      type="single"
      aria-label={label}
      orientation={isVertical ? "vertical" : "horizontal"}
      value={value}
      onValueChange={(next) => {
        const choice = choices.find((one) => one.value === next);
        if (choice) onChange(choice.value); // Empty when the active one is pressed again.
      }}
      className={cn(
        "inline-flex rounded-md border bg-background p-0.5",
        isVertical && "flex-col",
        className,
      )}
    >
      {choices.map((choice) => (
        <ToggleGroup.Item
          key={choice.value}
          value={choice.value}
          aria-label={choice.label}
          title={choice.icon ? choice.label : undefined}
          className={cn(
            "flex h-6.5 pointer-coarse:h-9 min-w-7 items-center justify-center gap-1.5 rounded-sm px-2 text-xs font-medium whitespace-nowrap text-muted transition-colors duration-150 hover:text-foreground data-[state=on]:bg-selected data-[state=on]:text-foreground [&_svg]:size-3.5",
            !isVertical && "flex-auto",
          )}
        >
          {choice.icon ?? choice.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
