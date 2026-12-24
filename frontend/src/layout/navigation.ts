import {
  CalendarDays,
  ChartColumnIncreasing,
  Compass,
  FileText,
  Gauge,
  GraduationCap,
  House,
  type LucideIcon,
  Route,
  Send,
  Settings2,
  UserRound,
} from "lucide-react";

export interface PageLink {
  path: string;
  name:
    | "overview"
    | "discover"
    | "applications"
    | "calendar"
    | "commute"
    | "skills"
    | "cv"
    | "analytics"
    | "usage"
    | "profile"
    | "settings";
  icon: LucideIcon;
}

/** Only pages that exist. Planned ones are not announced in the interface. */
export const PAGES: PageLink[] = [
  { path: "/", name: "overview", icon: House },
  { path: "/discover", name: "discover", icon: Compass },
  { path: "/applications", name: "applications", icon: Send },
  { path: "/calendar", name: "calendar", icon: CalendarDays },
  { path: "/commute", name: "commute", icon: Route },
  { path: "/skills", name: "skills", icon: GraduationCap },
  { path: "/cv", name: "cv", icon: FileText },
  { path: "/analytics", name: "analytics", icon: ChartColumnIncreasing },
  { path: "/usage", name: "usage", icon: Gauge },
  { path: "/profile", name: "profile", icon: UserRound },
  { path: "/settings", name: "settings", icon: Settings2 },
];
