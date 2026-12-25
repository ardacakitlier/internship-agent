import {
  keepPreviousData,
  QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { ApiError, get, startSearch } from "./client";
import type { paths } from "./schema";

type JobFilters = NonNullable<paths["/api/v1/jobs"]["get"]["parameters"]["query"]>;
type ApplicationFilters = NonNullable<paths["/api/v1/applications"]["get"]["parameters"]["query"]>;

/** The agent writes to the database on its own, so a page that stays open asks again. */
const REFRESH = 60_000;
/** While a search runs, its progress changes about once a second. */
const REFRESH_PROGRESS = 1_000;

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        // A second try helps when the program is just starting, not when it gave a clear answer.
        retry: (count, error) => count < 1 && error instanceof ApiError && error.status === 0,
      },
    },
  });
}

export const useHealth = () =>
  useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => get("/api/v1/health", { signal }),
    staleTime: Infinity,
  });

export const useOverview = () =>
  useQuery({
    queryKey: ["overview"],
    queryFn: ({ signal }) => get("/api/v1/overview", { signal }),
    refetchInterval: REFRESH,
  });

/** How the search goes. When one has ended, all other answers are asked for again. */
export function useSearch() {
  const client = useQueryClient();
  const search = useQuery({
    queryKey: ["search"],
    queryFn: ({ signal }) => get("/api/v1/search", { signal }),
    refetchInterval: ({ state }) => (state.data?.progress?.is_running ? REFRESH_PROGRESS : REFRESH),
  });
  const newest = search.data ? (search.data.history[0]?.id ?? 0) : null;
  const seen = useRef(newest);
  useEffect(() => {
    if (seen.current !== null && seen.current !== newest) {
      void client.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== "search" });
    }
    seen.current = newest;
  }, [client, newest]);
  return search;
}

export function useStartSearch() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: startSearch,
    // Also after a refusal: another search may be running, or have ended a moment ago.
    onSettled: () => client.invalidateQueries({ queryKey: ["search"] }),
  });
}

export const useJobs = (query: JobFilters, enabled = true) =>
  useQuery({
    queryKey: ["jobs", query],
    queryFn: ({ signal }) => get("/api/v1/jobs", { query, signal }),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH,
    enabled,
  });

export const useJobFilterOptions = () =>
  useQuery({
    queryKey: ["jobs", "filters"],
    queryFn: ({ signal }) => get("/api/v1/jobs/filters", { signal }),
  });

export const useJob = (id: number | null) =>
  useQuery({
    queryKey: ["job", id],
    queryFn: ({ signal }) => get("/api/v1/jobs/{job_id}", { id: id ?? 0, signal }),
    enabled: id !== null,
  });

export const useApplications = (query: ApplicationFilters) =>
  useQuery({
    queryKey: ["applications", query],
    queryFn: ({ signal }) => get("/api/v1/applications", { query, signal }),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH,
  });

export const useCommute = () =>
  useQuery({
    queryKey: ["commute"],
    queryFn: ({ signal }) => get("/api/v1/commute", { signal }),
  });

export const useSkills = () =>
  useQuery({
    queryKey: ["skills"],
    queryFn: ({ signal }) => get("/api/v1/skills", { signal }),
  });

export const useCv = (listing: number | undefined) =>
  useQuery({
    queryKey: ["cv", listing],
    queryFn: ({ signal }) => get("/api/v1/cv", { query: listing ? { listing } : {}, signal }),
    placeholderData: keepPreviousData,
  });

export const useCalendar = (week: string | undefined) =>
  useQuery({
    queryKey: ["calendar", week],
    queryFn: ({ signal }) => get("/api/v1/calendar", { query: week ? { week } : {}, signal }),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH,
  });

export const useAnalytics = () =>
  useQuery({
    queryKey: ["analytics"],
    queryFn: ({ signal }) => get("/api/v1/analytics", { signal }),
    refetchInterval: REFRESH,
  });

export const useUsage = (days: number) =>
  useQuery({
    queryKey: ["usage", days],
    queryFn: ({ signal }) => get("/api/v1/usage", { query: { days }, signal }),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH,
  });

export const useProfile = () =>
  useQuery({
    queryKey: ["profile"],
    queryFn: ({ signal }) => get("/api/v1/profile", { signal }),
  });

export const useSettings = () =>
  useQuery({
    queryKey: ["settings"],
    queryFn: ({ signal }) => get("/api/v1/settings", { signal }),
  });
