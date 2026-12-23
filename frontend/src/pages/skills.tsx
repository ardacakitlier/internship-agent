import { Check, ChevronDown, GraduationCap, Plus } from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { isProfileMissing, type SkillsView } from "@/api/client";
import { useSkills } from "@/api/queries";
import { Page } from "@/components/page";
import { Panel } from "@/components/panel";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { JobLink } from "@/job/job-link";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { useAddressFilters } from "@/lib/use-address-filters";

type Skill = SkillsView["wanted"][number];
type Step = SkillsView["learn"][number];
type Listing = SkillsView["listings"][number];

const SHOWN = ["all", "yours", "missing"] as const;
const FIRST = 12;

function HaveIcon({ has, className }: { has: boolean; className?: string }) {
  const Icon = has ? Check : Plus;
  return (
    <Icon
      className={cn("size-4 shrink-0", has ? "text-chart-1" : "text-chart-2", className)}
      aria-hidden
    />
  );
}

/** Filled where required, and an outline where nice to have. The numbers stand next to it as text. */
function Bar({ skill, most }: { skill: Skill; most: number }) {
  const required = skill.yours ? "bg-chart-1" : "bg-chart-2";
  const optional = skill.yours ? "border-chart-1 bg-chart-1/20" : "border-chart-2 bg-chart-2/20";
  const width = (jobs: number[]) => ({ width: `${(jobs.length / most) * 100}%` });
  return (
    <span aria-hidden className="flex h-2 gap-0.5">
      {skill.required_in.length > 0 && (
        <span className={cn("rounded-r-xs", required)} style={width(skill.required_in)} />
      )}
      {skill.optional_in.length > 0 && (
        <span className={cn("rounded-r-xs border", optional)} style={width(skill.optional_in)} />
      )}
    </span>
  );
}

function Listings({ title, ids, listings }: ListingsProps) {
  const { t } = useTranslation();
  if (ids.length === 0) return null;
  return (
    <div>
      <h4 className="text-sm text-muted">{title}</h4>
      <ul className="mt-1 space-y-1 text-sm">
        {ids.map((id) => {
          const listing = listings.get(id);
          return (
            listing && (
              <li key={id}>
                <JobLink id={id} title={listing.title} />{" "}
                <span className="text-muted">{listing.company || t("common.noCompany")}</span>
              </li>
            )
          );
        })}
      </ul>
    </div>
  );
}

interface ListingsProps {
  title: string;
  ids: number[];
  listings: Map<number, Listing>;
}

interface SkillRowProps {
  skill: Skill;
  most: number;
  listings: Map<number, Listing>;
}

function SkillRow({ skill, most, listings }: SkillRowProps) {
  const { t } = useTranslation();
  const format = useFormat();
  const id = useId();
  const [isOpen, setIsOpen] = useState(false);
  const has = skill.yours !== null;
  return (
    <li>
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={id}
        onClick={() => {
          setIsOpen(!isOpen);
        }}
        className="grid w-full grid-cols-[1rem_minmax(0,8.5rem)_1fr_1.5rem_1rem] items-center gap-x-3 px-4 py-2 text-left text-sm transition-colors duration-150 -outline-offset-2 hover:bg-hover pointer-coarse:py-3"
      >
        <HaveIcon has={has} />
        <span className="font-medium wrap-anywhere">
          {skill.name}
          <span className="sr-only">, {t(has ? "skills.yours" : "skills.missing")},</span>
        </span>
        <Bar skill={skill} most={most} />
        <span className="text-right tabular-nums">
          {format.number(skill.jobs)}
          <span className="sr-only"> {t("skills.listings", { count: skill.jobs })}</span>
        </span>
        <ChevronDown
          aria-hidden
          className={cn(
            "size-4 text-muted transition-transform duration-150",
            isOpen && "rotate-180",
          )}
        />
      </button>
      <div id={id} hidden={!isOpen} className="space-y-3 pt-1 pr-4 pb-4 pl-11">
        {isOpen && (
          <>
            <p className="text-sm text-muted">
              {t(`skills.kind.${skill.kind}`)}
              {has && skill.yours !== skill.name && (
                <>. {t("skills.coveredBy", { skill: skill.yours })}</>
              )}
            </p>
            <Listings title={t("skills.requiredIn")} ids={skill.required_in} listings={listings} />
            <Listings title={t("skills.optionalIn")} ids={skill.optional_in} listings={listings} />
          </>
        )}
      </div>
    </li>
  );
}

function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
      <li className="flex items-center gap-1.5">
        <HaveIcon has /> {t("skills.yours")}
      </li>
      <li className="flex items-center gap-1.5">
        <HaveIcon has={false} /> {t("skills.missing")}
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="h-2 w-4 rounded-r-xs bg-foreground/70" />{" "}
        {t("skills.required")}
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="h-2 w-4 rounded-r-xs border border-foreground/70" />{" "}
        {t("skills.optional")}
      </li>
    </ul>
  );
}

function Wanted({ view, listings }: { view: SkillsView; listings: Map<number, Listing> }) {
  const { t } = useTranslation();
  const address = useAddressFilters();
  const show = address.choice("show", SHOWN) ?? "all";
  const [isWhole, setIsWhole] = useState(false);
  const chosen = view.wanted.filter(
    ({ yours }) => show === "all" || (show === "yours") === !!yours,
  );
  const most = view.wanted[0]?.jobs ?? 0;
  return (
    <Panel title={t("skills.wanted")} hint={t("skills.wantedHint")}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
        <Legend />
        <Segmented
          label={t("skills.show")}
          value={show}
          choices={SHOWN.map((value) => ({ value, label: t(`skills.showing.${value}`) }))}
          onChange={(value) => {
            address.change({ show: value === "all" ? null : value });
          }}
        />
      </div>
      {chosen.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">
          {t(show === "missing" ? "skills.noneMissing" : "skills.noneYours")}
        </p>
      ) : (
        <ol className="py-1.5">
          {chosen.slice(0, isWhole ? undefined : FIRST).map((skill) => (
            <SkillRow key={skill.name} skill={skill} most={most} listings={listings} />
          ))}
        </ol>
      )}
      {chosen.length > FIRST && !isWhole && (
        <div className="border-t px-4 py-3">
          <Button
            onClick={() => {
              setIsWhole(true);
            }}
          >
            {t("skills.showAll", { count: chosen.length })}
          </Button>
        </div>
      )}
      {view.not_asked_for.length > 0 && (
        <p className="border-t px-4 py-3 text-sm text-muted">
          {t("skills.notAskedFor", { skills: view.not_asked_for.join(", ") })}
        </p>
      )}
      {view.without_skills > 0 && (
        <p className="border-t px-4 py-3 text-sm text-muted">
          {t("skills.withoutSkills", { count: view.without_skills })}
        </p>
      )}
    </Panel>
  );
}

function StepRow({ step, listings }: { step: Step; listings: Map<number, Listing> }) {
  const { t } = useTranslation();
  const { name: skill, missing_in: missing, optional_in: optional, completes } = step;
  const project = step.project
    ? t("skills.project", { name: step.project })
    : t("skills.anyProject");
  const facts = [
    missing > 0 && t("skills.missingIn", { count: missing }),
    optional > 0 &&
      t(missing > 0 ? "skills.alsoOptionalIn" : "skills.onlyOptionalIn", { count: optional }),
    step.alternatives.length > 0 &&
      t("skills.alternatives", { skills: step.alternatives.join(", ") }),
    step.builds_on.length > 0 && t("skills.buildsOn", { skills: step.builds_on.join(", ") }),
  ];
  return (
    <div className="min-w-0 grow">
      <h3 className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="font-medium">{skill}</span>
        <span className="text-sm text-muted">{t(`skills.kind.${step.kind}`)}</span>
      </h3>
      <p className="mt-0.5 text-sm">{facts.filter((fact) => fact !== false).join(" ")}</p>
      {completes.length > 0 && (
        <div className="mt-2">
          <Listings title={t("skills.completes")} ids={completes} listings={listings} />
        </div>
      )}
      <p className="mt-2 text-sm">
        <span className="text-muted">{t("skills.idea")}</span>{" "}
        {t(`skills.ideas.${step.kind}`, { skill, project })}
      </p>
    </div>
  );
}

function Learn({ view, listings }: { view: SkillsView; listings: Map<number, Listing> }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("skills.learn")} hint={t("skills.learnHint")}>
      {view.learn.length === 0 ? (
        <EmptyState icon={Check} title={t("skills.nothingToLearn")} />
      ) : (
        <ol className="divide-y">
          {view.learn.map((step, index) => (
            <li key={step.name} className="flex gap-3 px-4 py-3">
              <span aria-hidden className="w-4 shrink-0 font-mono text-sm leading-6 text-muted">
                {index + 1}
              </span>
              <StepRow step={step} listings={listings} />
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

function Skills({ view }: { view: SkillsView }) {
  const { t } = useTranslation();
  const listings = new Map(view.listings.map((listing) => [listing.job_id, listing]));
  if (view.wanted.length === 0) {
    return (
      <EmptyState
        icon={GraduationCap}
        title={t("skills.empty")}
        hint={t("skills.emptyHint")}
        className="rounded-lg border bg-card"
      />
    );
  }
  return (
    <>
      <p className="max-w-prose">
        {t("skills.summary", { count: view.jobs })}{" "}
        <strong className="font-medium">
          {t("skills.nothingMissing", { count: view.nothing_missing })}
        </strong>
      </p>
      <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
        <Wanted view={view} listings={listings} />
        <Learn view={view} listings={listings} />
      </div>
    </>
  );
}

export function Component() {
  const { data, error, refetch } = useSkills();
  const { t } = useTranslation();

  if (error && !data) {
    return (
      <Page>
        {isProfileMissing(error) ? (
          <EmptyState
            icon={GraduationCap}
            title={t("errors.profile_missing")}
            className="rounded-lg border bg-card"
          />
        ) : (
          <ErrorState
            error={error}
            onRetry={() => void refetch()}
            className="rounded-lg border bg-card"
          />
        )}
      </Page>
    );
  }
  return (
    <Page>
      {data ? (
        <Skills view={data} />
      ) : (
        <Loading>
          <Skeleton className="h-6 w-80 max-w-full" />
          <div className="mt-5 grid gap-5 lg:grid-cols-[3fr_2fr]">
            <Skeleton className="h-120 rounded-lg" />
            <Skeleton className="h-96 rounded-lg" />
          </div>
        </Loading>
      )}
    </Page>
  );
}
