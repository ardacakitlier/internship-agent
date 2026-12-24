import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  className?: string;
}

/** Reports what was typed after a short pause, so that not every letter asks the API. */
export function SearchField({ label, value, onChange, className }: Props) {
  const [text, setText] = useState(value);
  const [reported, setReported] = useState(value);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  // The one of the newest render. An older one would undo what changed in the address since then.
  const report = useRef(onChange);
  useEffect(() => {
    report.current = onChange;
  }, [onChange]);

  // The value changed somewhere else, for example with "clear filters" or the back button.
  if (value !== reported) {
    setReported(value);
    setText(value);
  }

  useEffect(
    () => () => {
      clearTimeout(timer.current);
    },
    [],
  );

  function change(next: string) {
    setText(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setReported(next.trim());
      report.current(next.trim());
    }, 250);
  }

  return (
    <label className={cn("relative block", className)}>
      <span className="sr-only">{label}</span>
      <Search
        className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted"
        aria-hidden
      />
      <input
        type="search"
        value={text}
        maxLength={100}
        placeholder={label}
        onChange={(event) => {
          change(event.target.value);
        }}
        className="h-8 pointer-coarse:h-10 w-full rounded-md border bg-card pr-2.5 pl-8 text-sm transition-colors duration-150 placeholder:text-muted hover:border-border-strong"
      />
    </label>
  );
}
