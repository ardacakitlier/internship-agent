import { Tooltip as Radix } from "radix-ui";
import type { ReactElement, ReactNode } from "react";

interface Props {
  label: ReactNode;
  side?: "top" | "right" | "bottom" | "left";
  children: ReactElement;
}

/** Extra explanation only. Nothing important may live here, because touch screens have no hover. */
export function Tooltip({ label, side = "top", children }: Props) {
  return (
    <Radix.Root>
      <Radix.Trigger asChild>{children}</Radix.Trigger>
      <Radix.Portal>
        <Radix.Content
          side={side}
          sideOffset={6}
          collisionPadding={8}
          className="z-60 max-w-64 animate-fade-in rounded-md border bg-overlay px-2 py-1 text-xs text-foreground shadow-overlay"
        >
          {label}
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  );
}
