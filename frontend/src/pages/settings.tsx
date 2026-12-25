import {
  CircleAlert,
  CircleCheck,
  CircleDashed,
  CircleQuestionMark,
  ExternalLink,
  type LucideIcon,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import type { SettingsView } from "@/api/client";
import { useSettings } from "@/api/queries";
import { Page } from "@/components/page";
import { Fact, Facts, Panel } from "@/components/panel";
import { useRelativeTime } from "@/components/relative-time";
import { ErrorState, Loading } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { LanguageSwitcher, ThemeSwitcher } from "@/layout/preferences";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

type Integration = SettingsView["integrations"][number];
type Use = NonNullable<Integration["last_use"]>;

/** Green is only for what was seen working. A key that is filled in may still be wrong. */
const LOOKS: Record<Integration["state"], { icon: LucideIcon; color: string }> = {
  configured: { icon: CircleQuestionMark, color: "text-muted" },
  incomplete: { icon: CircleAlert, color: "text-warning" },
  unverified: { icon: CircleAlert, color: "text-warning" },
  not_configured: { icon: CircleDashed, color: "text-muted" },
  off: { icon: CircleDashed, color: "text-muted" },
};

function LastUse({ use }: { use: Use }) {
  const { t } = useTranslation();
  const format = useFormat();
  const when = useRelativeTime(use.at);
  const Icon = use.worked ? CircleCheck : CircleAlert;
  return (
    <span title={format.dateTime(use.at)}>
      <Icon
        className={cn(
          "mr-1.5 inline size-3.5 align-[-0.15em]",
          use.worked ? "text-success" : "text-error",
        )}
        aria-hidden
      />
      {t(use.worked ? "settings.use.worked" : "settings.use.failed", { when })}
    </span>
  );
}

function Appearance() {
  const { t } = useTranslation();
  return (
    <Panel title={t("settings.appearance")} hint={t("settings.appearanceHint")}>
      <div className="divide-y">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <span className="text-sm text-muted">{t("theme.label")}</span>
          <ThemeSwitcher />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <span className="text-sm text-muted">{t("language.label")}</span>
          <LanguageSwitcher />
        </div>
      </div>
    </Panel>
  );
}

function Automation({ data }: { data: SettingsView }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("settings.automation")} hint={t("settings.automationHint")}>
      <Facts>
        <Fact name={t("settings.schedule")}>
          {data.run_at
            ? t("settings.scheduleValue", { time: data.run_at })
            : t("settings.scheduleOff")}
        </Fact>
        <Fact name={t("settings.emails")}>
          {t(data.creates_gmail_drafts ? "settings.emailsGmail" : "settings.emailsTest")}
        </Fact>
      </Facts>
    </Panel>
  );
}

function Ai({ ai }: { ai: SettingsView["ai"] }) {
  const { t } = useTranslation();
  const limit = (limits: typeof ai.letters) =>
    ai.mode === "free"
      ? t("usage.noLimit")
      : t("settings.limitValue", { day: limits.per_day, month: limits.per_month });
  return (
    <Panel title={t("settings.ai")}>
      <Facts>
        <Fact name={t("usage.mode")}>{t(`usage.modes.${ai.mode}`)}</Fact>
        <Fact name={t("usage.assessModel")}>
          <span className="font-mono">{ai.assess_model}</span>
        </Fact>
        <Fact name={t("usage.letterModel")}>
          <span className="font-mono">{ai.letter_model}</span>
        </Fact>
        <Fact name={t("settings.readingLimit")}>{limit(ai.assessments)}</Fact>
        <Fact name={t("settings.letterLimit")}>{limit(ai.letters)}</Fact>
        <Fact name={t("settings.timezone")}>{ai.timezone}</Fact>
      </Facts>
    </Panel>
  );
}

function Integrations({ data }: { data: SettingsView }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("settings.integrations")} hint={t("settings.integrationsHint")}>
      <Facts>
        {data.integrations.map(({ name, state, last_use: use }) => {
          const { icon: Icon, color } = LOOKS[state];
          return (
            <Fact key={name} name={t(`settings.integration.${name}`)}>
              {use ? (
                <LastUse use={use} />
              ) : (
                <>
                  <Icon
                    className={cn("mr-1.5 inline size-3.5 align-[-0.15em]", color)}
                    aria-hidden
                  />
                  {t(`settings.state.${state}`)}
                </>
              )}
            </Fact>
          );
        })}
      </Facts>
    </Panel>
  );
}

function About({ data }: { data: SettingsView }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("settings.about")} hint={t("app.tagline")}>
      <Facts>
        <Fact name={t("settings.version")}>
          <span className="font-mono">{data.version}</span>
        </Fact>
        <Fact name={t("settings.data")}>
          {t(data.is_demo ? "settings.dataDemo" : "settings.dataReal")}
        </Fact>
        <Fact name={t("settings.access")}>{t("settings.accessValue")}</Fact>
        <Fact name="API">
          <a
            href="/api-docs/index.html"
            target="_blank"
            rel="noreferrer"
            className="rounded-sm text-accent-text underline-offset-4 hover:underline"
          >
            {t("settings.apiDocs")}
            <ExternalLink className="ml-1.5 inline size-3.5 align-[-0.15em]" aria-hidden />
            <span className="sr-only">({t("common.newTab")})</span>
          </a>
        </Fact>
      </Facts>
    </Panel>
  );
}

export function Component() {
  const { data, error, refetch } = useSettings();
  return (
    <Page>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <div className="min-w-0 space-y-5">
          {/* Works without the API, because it is kept in the browser. */}
          <Appearance />
          {data && <Automation data={data} />}
          {data && <Integrations data={data} />}
        </div>
        <div className="min-w-0 space-y-5">
          {data ? (
            <>
              <Ai ai={data.ai} />
              <About data={data} />
            </>
          ) : error ? (
            <ErrorState error={error} onRetry={() => void refetch()} />
          ) : (
            <Loading>
              <Skeleton className="h-72 rounded-lg" />
            </Loading>
          )}
        </div>
      </div>
    </Page>
  );
}
