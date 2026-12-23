import { Command } from "cmdk";
import { Languages, Search, SunMoon } from "lucide-react";
import { Dialog } from "radix-ui";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { useJobs } from "@/api/queries";
import { overlayStyles } from "@/components/ui/sheet";
import { LANGUAGE_NAMES } from "@/i18n";
import { JobStatusIcon } from "@/job/status";
import { useJobPanel } from "@/job/use-job-panel";
import { cn } from "@/lib/cn";
import { useReturnFocus } from "@/lib/use-return-focus";
import { language, theme } from "@/lib/preferences";
import { simplify } from "@/lib/text";
import { useDebounced } from "@/lib/use-debounced";
import { PAGES } from "./navigation";

interface ItemProps {
  id: string;
  onSelect: () => void;
  icon: ReactNode;
  children: ReactNode;
}

function Item({ id, onSelect, icon, children }: ItemProps) {
  return (
    <Command.Item
      value={id}
      onSelect={onSelect}
      className="flex min-h-9 cursor-pointer items-center gap-3 rounded-md px-3 py-1.5 text-sm select-none data-[selected=true]:bg-hover [&_svg]:size-4 [&_svg]:shrink-0"
    >
      <span className="text-muted">{icon}</span>
      {children}
    </Command.Item>
  );
}

const groupStyles =
  "[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-muted";

function Palette({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const panel = useJobPanel();
  const [text, setText] = useState("");
  const query = useDebounced(text.trim());
  const jobs = useJobs({ q: query, page_size: 6 }, query.length > 1);

  const matches = (label: string) => simplify(label).includes(simplify(text.trim()));
  const pages = PAGES.map((page) => ({ ...page, label: t(`nav.${page.name}`) })).filter((page) =>
    matches(page.label),
  );
  const actions = [
    ...theme.values.map((value) => ({
      id: `theme-${value}`,
      label: t("command.useTheme", { theme: t(`theme.${value}`) }),
      icon: <SunMoon aria-hidden />,
      run: () => {
        theme.set(value);
      },
    })),
    ...language.values.map((value) => ({
      id: `language-${value}`,
      label: t("command.useLanguage", { language: LANGUAGE_NAMES[value] }),
      icon: <Languages aria-hidden />,
      run: () => {
        language.set(value);
      },
    })),
  ].filter((action) => matches(action.label));
  const found = query.length > 1 ? (jobs.data?.items ?? []) : [];
  const isSearching = text.trim().length > 1 && (jobs.isFetching || query !== text.trim());

  function run(action: () => void) {
    onClose();
    action();
  }

  return (
    <Command shouldFilter={false} loop label={t("command.title")}>
      <div className="flex items-center gap-3 border-b px-4">
        <Search className="size-4 shrink-0 text-muted" aria-hidden />
        <Command.Input
          value={text}
          onValueChange={setText}
          maxLength={100}
          placeholder={t("command.placeholder")}
          className="h-12 w-full bg-transparent text-base outline-none placeholder:text-muted"
        />
      </div>
      <Command.List className="max-h-[min(24rem,60vh)] overflow-y-auto p-1.5">
        {!isSearching && (
          <Command.Empty className="px-3 py-8 text-center text-sm text-muted">
            {t("command.empty", { text: text.trim() })}
          </Command.Empty>
        )}
        {pages.length > 0 && (
          <Command.Group heading={t("command.pages")} className={groupStyles}>
            {pages.map(({ path, label, icon: Icon }) => (
              <Item
                key={path}
                id={path}
                icon={<Icon aria-hidden />}
                onSelect={() => {
                  run(() => void navigate(path));
                }}
              >
                {label}
              </Item>
            ))}
          </Command.Group>
        )}
        {found.length > 0 && (
          <Command.Group heading={t("command.jobs")} className={groupStyles}>
            {found.map((job) => (
              <Item
                key={job.id}
                id={`job-${job.id}`}
                icon={<JobStatusIcon status={job.application ?? job.status} />}
                onSelect={() => {
                  run(() => {
                    panel.open(job.id);
                  });
                }}
              >
                <span className="min-w-0 max-sm:line-clamp-2 sm:truncate">{job.title}</span>
                <span className="ml-auto min-w-0 shrink-0 truncate pl-4 text-muted max-sm:hidden">
                  {job.company}
                </span>
              </Item>
            ))}
          </Command.Group>
        )}
        {isSearching && found.length === 0 && (
          <Command.Loading className="px-3 py-3 text-sm text-muted">
            {t("command.searching")}
          </Command.Loading>
        )}
        {actions.length > 0 && (
          <Command.Group heading={t("command.actions")} className={groupStyles}>
            {actions.map((action) => (
              <Item
                key={action.id}
                id={action.id}
                icon={action.icon}
                onSelect={() => {
                  run(action.run);
                }}
              >
                {action.label}
              </Item>
            ))}
          </Command.Group>
        )}
      </Command.List>
    </Command>
  );
}

interface Props {
  isOpen: boolean;
  onOpenChange: (isOpen: boolean) => void;
}

export function CommandPalette({ isOpen, onOpenChange }: Props) {
  const { t } = useTranslation();
  const { remember, onCloseAutoFocus } = useReturnFocus();
  return (
    <Dialog.Root open={isOpen} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={cn(overlayStyles, "z-60")} />
        <Dialog.Content
          aria-describedby={undefined}
          onOpenAutoFocus={remember}
          onCloseAutoFocus={onCloseAutoFocus}
          className="fixed top-[12vh] left-1/2 z-60 w-[calc(100vw-2rem)] max-w-xl -translate-x-1/2 animate-fade-in overflow-hidden rounded-lg border bg-overlay shadow-overlay outline-none"
        >
          <Dialog.Title className="sr-only">{t("command.title")}</Dialog.Title>
          <Palette
            onClose={() => {
              onOpenChange(false);
            }}
          />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
