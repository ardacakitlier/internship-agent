import { useCallback } from "react";
import { useSearchParams } from "react-router";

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
      setParams((current) => {
        current.set(NAME, String(job));
        return current;
      });
    },
    [setParams],
  );
  const close = useCallback(() => {
    setParams(
      (current) => {
        current.delete(NAME);
        return current;
      },
      { replace: true, preventScrollReset: true },
    );
  }, [setParams]);

  return { id, addressOf, open, close };
}
