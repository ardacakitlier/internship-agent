import { useTranslation } from "react-i18next";
import { Link, NavLink } from "react-router";
import { isProfileMissing } from "@/api/client";
import { useHealth, useProfile } from "@/api/queries";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/cn";
import { Logo } from "./logo";
import { PAGES } from "./navigation";
import { LanguageSwitcher, ThemeSwitcher } from "./preferences";

function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean);
  return [words[0], words.length > 1 ? words.at(-1) : undefined]
    .map((word) => word?.charAt(0) ?? "")
    .join("")
    .toLocaleUpperCase();
}

function Identity({ isCollapsed }: { isCollapsed: boolean }) {
  const { t } = useTranslation();
  const profile = useProfile();
  const name =
    profile.data?.name ??
    (isProfileMissing(profile.error)
      ? t("nav.noProfile")
      : profile.isError
        ? t("nav.profile")
        : "");
  const link = (
    <Link
      to="/profile"
      className={cn(
        "flex items-center gap-2.5 rounded-md p-1.5 transition-colors duration-150 hover:bg-selected/50",
        isCollapsed && "justify-center",
      )}
    >
      <span
        aria-hidden
        className="flex size-7 shrink-0 items-center justify-center rounded-md border bg-card text-xs font-medium"
      >
        {profile.data ? initials(profile.data.name) : "?"}
      </span>
      {isCollapsed ? (
        <span className="sr-only">{name || t("nav.profile")}</span>
      ) : (
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium">{name}</span>
          {profile.data && (
            <span className="block truncate text-xs text-muted">
              {profile.data.education.university}
            </span>
          )}
        </span>
      )}
    </Link>
  );
  return isCollapsed ? (
    <Tooltip label={name} side="right">
      {link}
    </Tooltip>
  ) : (
    link
  );
}

interface Props {
  isCollapsed?: boolean;
  /** The mobile drawer closes when a page is chosen. */
  onNavigate?: () => void;
}

export function Sidebar({ isCollapsed = false, onNavigate }: Props) {
  const { t } = useTranslation();
  const health = useHealth();
  return (
    <div className="flex h-full flex-col bg-sidebar">
      <Link
        to="/"
        onClick={onNavigate}
        aria-label="InternOS"
        className={cn(
          "flex h-14 shrink-0 items-center gap-2.5 px-4 text-lg font-semibold tracking-tight",
          isCollapsed && "justify-center px-0",
        )}
      >
        <Logo className="h-4" />
        {!isCollapsed && "InternOS"}
      </Link>

      <nav aria-label={t("nav.label")} className="min-h-0 grow overflow-y-auto px-2 py-2">
        <ul className="space-y-0.5">
          {PAGES.map(({ path, name, icon: Icon }) => {
            const label = t(`nav.${name}`);
            const link = (
              <NavLink
                to={path}
                end={path === "/"}
                onClick={onNavigate}
                aria-label={isCollapsed ? label : undefined}
                // React Router adds aria-current. A function here would not survive the tooltip.
                className={cn(
                  "flex h-8 pointer-coarse:h-10 items-center gap-2.5 rounded-md px-2.5 text-sm font-medium text-muted transition-colors duration-150 hover:bg-selected/50 hover:text-foreground aria-[current=page]:bg-selected aria-[current=page]:text-foreground aria-[current=page]:[&_svg]:text-accent-text",
                  isCollapsed && "justify-center px-0",
                )}
              >
                <Icon className="size-4 shrink-0" aria-hidden />
                {!isCollapsed && label}
              </NavLink>
            );
            return (
              <li key={path}>
                {isCollapsed ? (
                  <Tooltip label={label} side="right">
                    {link}
                  </Tooltip>
                ) : (
                  link
                )}
              </li>
            );
          })}
        </ul>
      </nav>

      <div
        className={cn("shrink-0 space-y-2 px-2 pb-3", isCollapsed && "flex flex-col items-center")}
      >
        <div className={cn("flex gap-2 px-1", isCollapsed && "flex-col px-0")}>
          <ThemeSwitcher isShort isVertical={isCollapsed} className="grow" />
          <LanguageSwitcher isShort isVertical={isCollapsed} />
        </div>
        <div className="w-full border-t pt-2">
          <Identity isCollapsed={isCollapsed} />
        </div>
        {!isCollapsed && health.data && (
          <p className="px-1.5 font-mono text-xs text-muted">
            {t("nav.version", { version: health.data.version })}
          </p>
        )}
      </div>
    </div>
  );
}
