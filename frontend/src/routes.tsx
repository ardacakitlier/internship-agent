import type { RouteObject } from "react-router";
import { AppShell } from "./layout/app-shell";
import { Crash, NotFound } from "./pages/problem";

/** Every page is loaded when it is first opened. The charts are the largest part. */
export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    // Shown for a moment while the first page is loaded. The page has its own skeleton after that.
    hydrateFallbackElement: <></>,
    children: [
      {
        errorElement: <Crash />,
        children: [
          { index: true, lazy: () => import("./pages/overview") },
          { path: "discover", lazy: () => import("./pages/discover") },
          { path: "applications", lazy: () => import("./pages/applications") },
          { path: "calendar", lazy: () => import("./pages/calendar") },
          { path: "commute", lazy: () => import("./pages/commute") },
          { path: "skills", lazy: () => import("./pages/skills") },
          { path: "cv", lazy: () => import("./pages/cv") },
          { path: "analytics", lazy: () => import("./pages/analytics") },
          { path: "usage", lazy: () => import("./pages/usage") },
          { path: "profile", lazy: () => import("./pages/profile") },
          { path: "settings", lazy: () => import("./pages/settings") },
          { path: "*", element: <NotFound /> },
        ],
      },
    ],
  },
];
