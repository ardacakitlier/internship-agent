import type { ReactNode } from "react";
import { Link } from "react-router";

/** One panel with four cells: these numbers belong together. */
export function Figures({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border xl:grid-cols-4">
      {children}
    </div>
  );
}

interface Props {
  name: string;
  value: ReactNode;
  hint?: string;
  /** Where the list behind the number is, if there is one. */
  to?: string;
}

export function Figure({ name, value, hint, to }: Props) {
  const content = (
    <>
      <span className="block text-sm text-muted">{name}</span>
      <span className="mt-1 block text-2xl font-semibold tracking-tight tabular-nums">{value}</span>
      {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
    </>
  );
  if (!to) return <div className="bg-card p-4">{content}</div>;
  return (
    <Link
      to={to}
      className="block bg-card p-4 transition-colors duration-150 hover:bg-hover focus-visible:-outline-offset-2"
    >
      {content}
    </Link>
  );
}
