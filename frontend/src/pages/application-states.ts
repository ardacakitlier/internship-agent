import type { ApplicationState } from "@/api/client";

/** In the order in which an application moves. */
export const APPLICATION_STATES: ApplicationState[] = [
  "offered",
  "draft",
  "sending",
  "unconfirmed",
  "failed",
  "applied",
  "interview",
  "job_offer",
  "rejection",
  "cancelled",
  "skipped",
];
