import type { ReactNode } from "react";
import { useId } from "react";
import { cn } from "@/lib/cn";

interface Props {
  title: string;
  hint?: ReactNode;
  /** A link or control at the end of the heading row. */
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function Panel({ title, hint, action, className, children }: Props) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className={cn("min-w-0 overflow-hidden rounded-lg border bg-card", className)}
    >
      <header className="flex min-h-12 items-center justify-between gap-4 border-b px-4 py-2.5">
        <div className="min-w-0">
          <h2 id={id} className="font-medium">
            {title}
          </h2>
          {hint && <p className="mt-0.5 max-w-prose text-sm text-muted">{hint}</p>}
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}

/** Names and values. The value moves below its name when there is little room. */
export function Facts({ children, className }: { children: ReactNode; className?: string }) {
  return <dl className={cn("divide-y", className)}>{children}</dl>;
}

export function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5 px-4 py-2.5">
      <dt className="text-sm text-muted">{name}</dt>
      <dd className="ml-auto min-w-0 text-right text-sm font-medium wrap-anywhere">{children}</dd>
    </div>
  );
}
