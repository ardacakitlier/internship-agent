import { useCallback } from "react";
import { useSearchParams } from "react-router";
import { newestParams } from "./newest-params";

type Change = Record<string, string | string[] | null>;

/** Filters live in the address, so that reload, back and bookmarks keep them. */
export function useAddressFilters() {
  const [params, setParams] = useSearchParams();

  const change = useCallback(
    (changes: Change) => {
      setParams(
        () => {
          const next = newestParams();
          if (!("page" in changes)) next.delete("page"); // Page 7 of other results may not exist.
          for (const [name, value] of Object.entries(changes)) {
            next.delete(name);
            for (const one of [value ?? []].flat()) if (one) next.append(name, one);
          }
          return next;
        },
        { replace: true, preventScrollReset: !("page" in changes) },
      );
    },
    [setParams],
  );

  return {
    change,
    text: (name: string) => (params.get(name) ?? "").slice(0, 200),
    /** An address can be edited by hand, so only known values count. */
    choice: <T extends string>(name: string, allowed: readonly T[]): T | undefined =>
      allowed.find((one) => one === params.get(name)),
    choices: <T extends string>(name: string, allowed: readonly T[]): T[] =>
      allowed.filter((one) => params.getAll(name).includes(one)),
    page: () => {
      const page = Number(params.get("page"));
      return Number.isInteger(page) && page > 0 && page <= 100_000 ? page : 1;
    },
  };
}
