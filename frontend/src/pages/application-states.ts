import type { ApplicationState } from "@/api/client";

/** In the order in which an application moves. */
export const APPLICATION_STATES: ApplicationState[] = [
  "offered",
  "draft",
  "sending",
  "failed",
  "applied",
  "cancelled",
  "skipped",
];
