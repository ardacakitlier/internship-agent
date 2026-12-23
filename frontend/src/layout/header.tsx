import { FlaskConical, Menu, PanelLeft, Search, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useHealth, useOverview } from "@/api/queries";
import { useRelativeTime } from "@/components/relative-time";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

function DemoBadge() {
  const { t } = useTranslation();
  const health = useHealth();
  if (!health.data?.is_demo) return null;
  return (
    <Tooltip label={t("app.demoHint")} side="bottom">
      <button
        type="button"
        className="flex h-6 shrink-0 cursor-help items-center pointer-coarse:h-10 gap-1.5 rounded-md border border-accent/40 bg-accent/10 px-2 text-xs font-medium text-accent-text"
      >
        <FlaskConical className="size-3.5" aria-hidden />
        {t("app.demo")}
        <span className="sr-only">. {t("app.demoHint")}</span>
      </button>
    </Tooltip>
  );
}

function LastSearch({ at }: { at: string }) {
  const { t } = useTranslation();
  const format = useFormat();
  const when = useRelativeTime(at);
  return (
    <time dateTime={at} title={format.dateTime(at)}>
      {t("header.lastSearch", { when })}
    </time>
  );
}

function Status() {
  const { t } = useTranslation();
  const format = useFormat();
  const { data } = useOverview();
  if (!data) return null;
  const { ai } = data;
  const isFallback = ai.fallback?.is_on ?? false;
  const hint = isFallback
    ? t("header.aiFallback")
    : ai.mode === "free"
      ? t("usage.modeHint.free")
      : t("header.aiLeft", {
          assessments: format.number(ai.assessments_today.remaining),
          letters: format.number(ai.letters_today.remaining),
        });
  return (
    <div className="hidden items-center gap-4 text-sm text-muted xl:flex">
      {data.last_search ? (
        <LastSearch at={data.last_search.finished_at} />
      ) : (
        <span>{t("header.noSearch")}</span>
      )}
      <Tooltip label={hint} side="bottom">
        <span tabIndex={0} className="flex items-center gap-1.5 rounded-sm">
          {isFallback ? (
            <TriangleAlert className="size-3.5 text-warning" aria-hidden />
          ) : (
            <span
              aria-hidden
              className={cn(
                "size-1.5 rounded-full",
                ai.mode === "free" ? "bg-muted" : "bg-success",
              )}
            />
          )}
          {t("header.aiMode", { mode: t(`usage.modes.${ai.mode}`) })}
        </span>
      </Tooltip>
    </div>
  );
}

interface Props {
  title: string;
  isSidebarCollapsed: boolean;
  onToggleSidebar: () => void;
  onOpenMenu: () => void;
  onOpenSearch: () => void;
}

export function Header(props: Props) {
  const { t } = useTranslation();
  const toggleLabel = props.isSidebarCollapsed ? t("nav.expand") : t("nav.collapse");
  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b bg-background px-3 sm:px-4">
      <Button
        variant="ghost"
        size="icon"
        className="md:hidden"
        aria-label={t("nav.open")}
        onClick={props.onOpenMenu}
      >
        <Menu aria-hidden />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        className="hidden md:inline-flex"
        aria-label={toggleLabel}
        aria-expanded={!props.isSidebarCollapsed}
        onClick={props.onToggleSidebar}
      >
        <PanelLeft aria-hidden />
      </Button>
      <h1 className="min-w-0 truncate text-lg font-semibold tracking-tight">{props.title}</h1>
      <div className="ml-2">
        <DemoBadge />
      </div>
      <div className="ml-auto flex items-center gap-4">
        <Status />
        <button
          type="button"
          onClick={props.onOpenSearch}
          aria-keyshortcuts="Control+K"
          className="flex h-8 pointer-coarse:h-10 items-center gap-2 rounded-md text-sm text-muted transition-colors duration-150 hover:bg-hover hover:text-foreground max-sm:w-8 max-sm:pointer-coarse:w-10 max-sm:justify-center sm:w-56 sm:border sm:bg-card sm:px-2.5"
        >
          <Search className="size-4 shrink-0 sm:size-3.5" aria-hidden />
          <span className="truncate max-sm:sr-only">{t("header.search")}</span>
          <kbd
            aria-hidden
            className="ml-auto hidden shrink-0 whitespace-nowrap rounded-sm border bg-background px-1.5 font-mono text-xs sm:inline"
          >
            Ctrl K
          </kbd>
        </button>
      </div>
    </header>
  );
}
