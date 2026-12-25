import { useCallback } from "react";
import { useSearchParams } from "react-router";
import { newestParams } from "@/lib/newest-params";

const NAME = "job";

/** The open listing is part of the address, so that back, reload and a bookmark all work. */
export function useJobPanel() {
  const [params, setParams] = useSearchParams();
  const value = Number(params.get(NAME));
  const id = Number.isSafeInteger(value) && value > 0 ? value : null;

  /** For links: the same page and filters, with this listing open. */
  const addressOf = useCallback(
    (job: number) => {
      const next = new URLSearchParams(params);
      next.set(NAME, String(job));
      return { search: `?${next.toString()}` };
    },
    [params],
  );
  const open = useCallback(
    (job: number) => {
      setParams(() => {
        const next = newestParams();
        next.set(NAME, String(job));
        return next;
      });
    },
    [setParams],
  );
  const close = useCallback(() => {
    setParams(
      () => {
        const next = newestParams();
        next.delete(NAME);
        return next;
      },
      { replace: true, preventScrollReset: true },
    );
  }, [setParams]);

  return { id, addressOf, open, close };
}
