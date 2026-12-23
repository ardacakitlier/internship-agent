import { Link } from "react-router";
import { cn } from "@/lib/cn";
import { useJobPanel } from "./use-job-panel";

interface Props {
  id: number;
  title: string;
  /** The whole surrounding row reacts. That row needs the class `relative`. */
  isRow?: boolean;
  className?: string;
}

/** A real link, so that the keyboard, the middle button and "copy address" work. */
export function JobLink({ id, title, isRow = false, className }: Props) {
  const panel = useJobPanel();
  return (
    <Link
      to={panel.addressOf(id)}
      preventScrollReset
      className={cn(
        "font-medium wrap-anywhere",
        isRow
          ? "after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:rounded-sm focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-accent-text"
          : "underline-offset-4 hover:underline",
        className,
      )}
    >
      {title}
    </Link>
  );
}
