import { useEffect, useState } from "react";
import { useFormat } from "@/lib/format";

/** "3 hours ago", kept up to date while the page is open. */
export function useRelativeTime(at: string): string {
  const format = useFormat();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now());
    }, 60_000);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return format.relative(at, now);
}

export function RelativeTime({ at, className }: { at: string; className?: string }) {
  const format = useFormat();
  const text = useRelativeTime(at);
  return (
    <time dateTime={at} title={format.dateTime(at)} className={className}>
      {text}
    </time>
  );
}
