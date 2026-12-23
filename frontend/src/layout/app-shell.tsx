import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Outlet, ScrollRestoration, useLocation } from "react-router";
import { Sheet } from "@/components/ui/sheet";
import { JobPanel } from "@/job/job-panel";
import { cn } from "@/lib/cn";
import { sidebar, usePreference } from "@/lib/preferences";
import { CommandPalette } from "./command-palette";
import { Header } from "./header";
import { PAGES } from "./navigation";
import { Sidebar } from "./sidebar";

function usePageTitle(): string {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const page = PAGES.find(({ path }) => path === pathname);
  const title = page ? t(`nav.${page.name}`) : t("notFound.title");
  useEffect(() => {
    document.title = `${title} – InternOS`;
  }, [title]);
  return title;
}

export function AppShell() {
  const { t } = useTranslation();
  const title = usePageTitle();
  const [state, setState] = usePreference(sidebar);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const isCollapsed = state === "collapsed";

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault(); // Firefox would open its own search.
        setIsSearchOpen((isOpen) => !isOpen);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  return (
    <div className="flex min-h-dvh">
      <a
        href="#content"
        className="sr-only z-70 rounded-md bg-accent px-3 py-2 font-medium text-on-accent focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        {t("app.skip")}
      </a>
      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 border-r transition-[width] duration-200 md:block",
          isCollapsed ? "w-14" : "w-60",
        )}
      >
        <Sidebar isCollapsed={isCollapsed} />
      </aside>
      <Sheet
        isOpen={isMenuOpen}
        onClose={() => {
          setIsMenuOpen(false);
        }}
        side="left"
        title={t("nav.label")}
        className="w-64 max-w-[85vw] md:hidden"
      >
        <Sidebar
          onNavigate={() => {
            setIsMenuOpen(false);
          }}
        />
      </Sheet>
      <div className="flex min-w-0 grow flex-col">
        <Header
          title={title}
          isSidebarCollapsed={isCollapsed}
          onToggleSidebar={() => {
            setState(isCollapsed ? "open" : "collapsed");
          }}
          onOpenMenu={() => {
            setIsMenuOpen(true);
          }}
          onOpenSearch={() => {
            setIsSearchOpen(true);
          }}
        />
        <main id="content" tabIndex={-1} className="grow outline-none">
          <Outlet />
        </main>
      </div>
      <JobPanel />
      <CommandPalette isOpen={isSearchOpen} onOpenChange={setIsSearchOpen} />
      <ScrollRestoration />
    </div>
  );
}
