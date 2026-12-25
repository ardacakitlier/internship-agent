import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Overview } from "@/api/client";
import { Panel } from "@/components/panel";
import { JobStatusIcon } from "@/job/status";

/** The most pressing first: what may be in Gmail or not comes before everything else. */
const PARTS = [
  { name: "unconfirmed", icon: "unconfirmed", to: "/applications?state=unconfirmed" },
  { name: "unclear", icon: "unclear", to: "/applications?state=unclear" },
  { name: "replies", icon: "answered", to: "/applications?group=open_reply" },
  { name: "without_time", icon: "interview", to: "/calendar" },
  { name: "created", icon: "created", to: "/applications?state=created" },
  { name: "failed", icon: "failed", to: "/applications?state=failed" },
  { name: "draft", icon: "draft", to: "/applications?state=draft" },
  { name: "offered", icon: "offered", to: "/applications?state=offered" },
] as const;

/** What only the student can move on. Every part leads to its list, and nothing is sent here. */
export function Attention({ counts }: { counts: Overview["attention"] }) {
  const { t } = useTranslation();
  const waiting = PARTS.filter(({ name }) => counts[name] > 0);
  if (waiting.length === 0) return null;
  return (
    <Panel title={t("attention.title")} hint={t("attention.hint")}>
      <ul className="flex flex-wrap gap-px bg-border">
        {waiting.map(({ name, icon, to }) => (
          <li key={name} className="min-w-0 grow basis-72 bg-card">
            <Link
              to={to}
              className="flex h-full gap-2.5 px-4 py-3 text-sm transition-colors duration-150 hover:bg-hover focus-visible:-outline-offset-2"
            >
              <JobStatusIcon status={icon} className="mt-0.5 size-4" />
              <span className="min-w-0">
                <span className="block font-medium">
                  {t(`attention.${name}`, { count: counts[name] })}
                </span>
                <span className="block text-muted">{t(`attention.${name}Hint`)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
