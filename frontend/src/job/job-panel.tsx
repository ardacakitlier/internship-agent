import {
  Check,
  ExternalLink,
  FileText,
  History,
  type LucideIcon,
  Minus,
  Plus,
  X,
} from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { ApplicationDetail, JobDetail, Match } from "@/api/client";
import { useJob } from "@/api/queries";
import { Fact, Facts } from "@/components/panel";
import { ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { EligibilityLabel, Requirements } from "./eligibility";
import { NotRecorded, SourceName, Unknown, WeeklyTravel, WorkText } from "./facts";
import { InterviewFacts } from "./interview";
import { ListingNotes } from "./listing";
import { ScoreMeter } from "./score";
import { JobStatusIcon, JobStatusLabel } from "./status";
import { useJobPanel } from "./use-job-panel";

type Need = NonNullable<JobDetail["skills"]>[number];
type Keywords = NonNullable<NonNullable<JobDetail["score"]>["keywords"]>;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t px-5 py-5 sm:px-6">
      <h3 className="mb-3 font-medium">{title}</h3>
      {children}
    </section>
  );
}

/** A listing that wants 'Java or Kotlin' is content with either one. */
function SkillNeeds({ needs, title }: { needs: Need[]; title?: string }) {
  const { t } = useTranslation();
  if (needs.length === 0) return null;
  return (
    <div>
      {title && <p className="text-sm text-muted">{title}</p>}
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {needs.map(({ options, yours, level, is_optional: isOptional }) => {
          const Icon = yours ? Check : isOptional ? Minus : X;
          const color = yours ? "text-success" : isOptional ? "text-muted" : "text-error";
          return (
            <li key={options.join()} className="flex gap-1.5 text-sm">
              <Icon className={cn("mt-0.5 size-4 shrink-0", color)} aria-hidden />
              <span>
                {options.join(t("job.or"))}
                {level && <span className="text-muted"> ({t(`skillLevel.${level}`)})</span>}
                <span className="sr-only">, {t(yours ? "skills.yours" : "skills.missing")}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function SkillsRow({ needs }: { needs: Need[] }) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-[5.5rem_1fr] gap-x-3 py-2">
      <dt className="text-sm text-muted">{t("job.skills")}</dt>
      <dd className="space-y-2">
        {needs.length === 0 && <p className="text-sm text-muted">{t("job.skillsNone")}</p>}
        <SkillNeeds needs={needs.filter((need) => !need.is_optional)} />
        <SkillNeeds needs={needs.filter((need) => need.is_optional)} title={t("skills.optional")} />
      </dd>
    </div>
  );
}

/** Every skill that the listing names, and what it brings of the most it could. */
function CountedSkills({ parts }: { parts: Keywords }) {
  const { t } = useTranslation();
  const { skills, worth, asked } = parts;
  if (skills.length === 0) {
    return <p className="mt-4 text-sm text-muted">{t("job.skillsNoneCounted")}</p>;
  }
  const part = (points: number, most: number) => (
    <span className="shrink-0 font-mono tabular-nums">{t("job.scorePart", { points, most })}</span>
  );
  const about = ({ is_optional: isOptional, yours, level }: Keywords["skills"][number]) => {
    const need = t(isOptional ? "skills.optional" : "skills.required");
    if (!yours) return t("job.skillMissing", { need });
    if (!level) return t("job.skillYoursOpen", { need, skill: yours });
    return t("job.skillYours", { need, skill: yours, level: t(`skillLevel.${level}`) });
  };
  return (
    <div className="mt-5">
      <h4 className="mb-1.5 text-sm text-muted">{t("job.skillsCounted")}</h4>
      <ul className="divide-y rounded-md border text-sm">
        {skills.map((skill) => (
          <li key={skill.options.join()} className="flex justify-between gap-4 px-3 py-2">
            <span className="min-w-0 wrap-anywhere">
              {skill.options.join(t("job.or"))}
              <span className="block text-muted">{about(skill)}</span>
            </span>
            {part(skill.worth, skill.most)}
          </li>
        ))}
        <li className="flex justify-between gap-4 px-3 py-2 font-medium">
          {t("job.skillsTotal")}
          {part(worth, asked)}
        </li>
      </ul>
      <p className="mt-3 text-sm">
        {t("job.skillsSum", {
          most: parts.most_for_skills,
          worth,
          asked,
          points: parts.for_skills,
        })}
      </p>
      <p className="mt-1 text-sm text-muted">
        {asked > skills.reduce((sum, { most }) => sum + most, 0) &&
          `${t("job.skillsFew", { asked })} `}
        {t("job.skillsRule")}
      </p>
    </div>
  );
}

/** The sum that the agent worked out, one line for each part. */
function ScoreParts({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { score, match } = job;
  if (!score || !match) return null;
  const { keywords } = score;
  return (
    <Section title={t("job.score")}>
      <Facts className="-mx-4 -my-2.5">
        {keywords ? (
          <>
            <Fact name={t("job.scoreStart")}>{format.number(keywords.start)}</Fact>
            <Fact name={t("job.scoreForSkills")}>
              {t("job.scorePart", { points: keywords.for_skills, most: keywords.most_for_skills })}
            </Fact>
            <Fact
              name={`${t("job.scoreForInterests")} (${keywords.interests.join(", ") || t("job.scoreNone")})`}
            >
              {t("job.scorePart", {
                points: keywords.for_interests,
                most: keywords.most_for_interests,
              })}
            </Fact>
          </>
        ) : (
          <Fact name={t("job.scoreSkills")}>{format.number(score.skills)}</Fact>
        )}
        <Fact name={t("job.scoreTrip")}>
          {score.commute > 0
            ? t("commute.pointsOff", { count: score.commute })
            : t("commute.noPoints")}
        </Fact>
        <Fact name={t("match.label")}>{format.number(match.score)}</Fact>
        <Fact name={t("job.scoreMinimum")}>{format.number(score.minimum)}</Fact>
      </Facts>
      {keywords ? (
        <CountedSkills parts={keywords} />
      ) : (
        <p className="mt-4 text-sm text-muted">
          {t(match.assessed_by === "ai" ? "job.scoreByAi" : "job.scoreOutdated")}
        </p>
      )}
    </Section>
  );
}

interface ReasonsProps {
  title: string;
  icon: LucideIcon;
  reasons: string[];
}

function Reasons({ title, icon: Icon, reasons }: ReasonsProps) {
  const { t } = useTranslation();
  return (
    <div>
      <h4 className="mb-1.5 text-sm text-muted">{title}</h4>
      {reasons.length === 0 ? (
        <p className="text-sm text-muted">{t("job.none")}</p>
      ) : (
        <ul className="space-y-1.5">
          {reasons.map((reason, index) => (
            <li key={index} className="flex gap-2 text-sm wrap-anywhere">
              <Icon className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />
              <span className="min-w-0">{reason}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Assessment({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  if (!job.match) {
    return (
      <Section title={t("job.fit")}>
        <p className="text-sm text-muted">{t("job.notAssessed")}</p>
      </Section>
    );
  }
  return (
    <Section title={t("job.fit")}>
      <dl className="-my-2">{job.skills && <SkillsRow needs={job.skills} />}</dl>
      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <Reasons title={t("job.for")} icon={Plus} reasons={job.reasons_for} />
        <Reasons title={t("job.against")} icon={Minus} reasons={job.reasons_against} />
      </div>
      {job.profile_changed && (
        <p className="mt-4 flex gap-2 text-sm">
          <History className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          {t("job.profileChanged")}
        </p>
      )}
      <p className="mt-4 text-sm text-muted">{t("job.reasonsNote")}</p>
    </Section>
  );
}

/** Whether there is a draft, why not, and what helps. */
function Attempt({ application }: { application: ApplicationDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { state, problem, attempted_at: at, is_retry_safe: isSafe } = application;
  if (isSafe === null) return null;
  const next =
    state === "creating" || state === "unclear" || state === "unconfirmed"
      ? state
      : (problem ?? "unknown");
  const rows: [string, ReactNode][] = [
    [t("job.lastAttempt"), at ? format.dateTime(at) : t("common.notRecorded")],
  ];
  if (state === "failed") {
    rows.push([t("job.reason"), problem ? t(`detail.${problem}`) : t("common.notRecorded")]);
  }
  rows.push(
    [t("job.retry"), t(isSafe ? "job.retrySafe" : "job.retryUnsafe")],
    [t("job.nextStep"), t(`nextStep.${next}`)],
  );
  return (
    <dl className="mt-3 divide-y rounded-md border text-sm">
      {rows.map(([name, value]) => (
        <div key={name} className="grid gap-x-3 px-3 py-2 sm:grid-cols-[7.5rem_1fr]">
          <dt className="text-muted">{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** How the company takes applications, which CV goes with one, and who fills in the recipient. */
function HowToApply({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  const { method, chosen_cv: chosen } = job;
  const inDraft = job.application_detail?.cv_version ?? null;
  const cv =
    inDraft !== null
      ? t("cv.version", { number: inDraft })
      : chosen &&
        (chosen.version === null
          ? t("cv.ownFile")
          : t(chosen.is_for_listing ? "cv.versionFor" : "cv.version", { number: chosen.version }));
  return (
    <dl className="mt-4 space-y-3 text-sm">
      <div>
        <dt className="text-muted">{t("method.label")}</dt>
        <dd>
          <span className="font-medium">{t(`method.${method}`)}</span>
          <span className="block max-w-prose text-muted">{t(`method.${method}Hint`)}</span>
        </dd>
      </div>
      {method !== "portal" && job.status !== "applied" && (
        <div>
          <dt className="text-muted">{t("job.recipient")}</dt>
          <dd>
            <span className="font-medium">{t("job.recipientEmpty")}</span>
            <span className="block max-w-prose text-muted">{t("job.recipientHint")}</span>
          </dd>
        </div>
      )}
      {cv && (
        <div>
          <dt className="text-muted">{t(inDraft !== null ? "job.cvInDraft" : "job.cvChosen")}</dt>
          <dd className="font-medium">{cv}</dd>
        </div>
      )}
    </dl>
  );
}

function Application({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  const application = job.application_detail;
  const status = application?.state ?? job.status;
  return (
    <Section title={t("job.application")}>
      <JobStatusLabel status={status} className="font-medium" />
      <p className="mt-1 max-w-prose text-sm text-muted">{t(`statusHint.${status}`)}</p>
      {application?.open_reply && (
        <p className="mt-3 flex gap-2 rounded-md border px-3 py-2 text-sm">
          <JobStatusIcon status="answered" className="mt-0.5 size-4" />
          <span>
            <span className="block font-medium">{t(`reply.${application.open_reply}`)}</span>
            <span className="text-muted">
              {t(application.open_reply === "undelivered" ? "reply.undeliveredHint" : "reply.hint")}
            </span>
          </span>
        </p>
      )}
      {job.interview && (
        <div className="mt-3 rounded-md border px-3 py-2">
          <InterviewFacts interview={job.interview} />
        </div>
      )}
      {application && <Attempt application={application} />}
      <HowToApply job={job} />
      <h4 className="mt-4 mb-2 text-sm text-muted">{t("job.history")}</h4>
      {job.history.length === 0 ? (
        <p className="text-sm text-muted">{t("job.historyEmpty")}</p>
      ) : (
        <ol className="space-y-2 border-l pl-4">
          {job.history.map((event, index) => (
            <li key={index} className="relative text-sm">
              <span
                aria-hidden
                className="absolute top-1.5 -left-[1.25rem] size-1.75 rounded-full bg-muted"
              />
              {t(`activity.${event.kind}`)}
              {event.detail && (
                <span className="block text-muted">{t(`detail.${event.detail}`)}</span>
              )}
              <time dateTime={event.at} className="block text-xs text-muted">
                {format.dateTime(event.at)}
              </time>
            </li>
          ))}
        </ol>
      )}
      {job.history.length > 0 && !job.is_history_complete && (
        <p className="mt-3 text-sm text-muted">{t("job.historyPartial")}</p>
      )}
      <p className="mt-4 text-sm text-muted">
        {t(job.status === "applied" ? "job.trackNote" : "job.telegramNote")}
      </p>
    </Section>
  );
}

function CommuteFacts({ commute }: { commute: NonNullable<JobDetail["commute"]> }) {
  const { t } = useTranslation();
  const { campus_minutes: campus, points } = commute;
  return (
    <>
      {campus !== null && (
        <Fact name={t("commute.fromCampus")}>{t("common.minutes", { count: campus })}</Fact>
      )}
      {commute.weekly_hours !== null && (
        <Fact name={t("commute.onTheWay")}>
          <WeeklyTravel commute={commute} />
        </Fact>
      )}
      {points !== null && points > 0 && (
        <Fact name={t("commute.score")}>{t("commute.pointsOff", { count: points })}</Fact>
      )}
    </>
  );
}

function Details({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <Section title={t("job.facts")}>
      <Facts className="-mx-4 -my-2.5">
        <Fact name={t("discover.field")}>{t(`analytics.position.${job.position}`)}</Fact>
        <Fact name={t("job.place")}>{job.location || <Unknown />}</Fact>
        <Fact name={t("job.office")}>{job.office_address ?? <Unknown />}</Fact>
        <Fact name={t("job.work")}>
          <WorkText job={job} />
        </Fact>
        {job.commute?.is_exact && <CommuteFacts commute={job.commute} />}
        <Fact name={t("job.season")}>{job.season ? t(`job.${job.season}`) : <Unknown />}</Fact>
        <Fact name={t("job.source", { count: job.sources.length })}>
          {job.sources.map((source, index) => (
            <span key={source}>
              {index > 0 && ", "}
              <SourceName source={source} />
            </span>
          ))}
        </Fact>
        <Fact name={t("job.posted")}>
          {job.posted_at ? format.date(job.posted_at) : <Unknown />}
        </Fact>
        <Fact name={t("job.closes")}>
          {job.closes_on ? format.day(job.closes_on) : <Unknown />}
        </Fact>
        <Fact name={t("job.found")}>
          {job.found_at ? format.dateTime(job.found_at) : <NotRecorded />}
        </Fact>
        <Fact name={t("job.id")}>
          <span className="font-mono">{job.id}</span>
        </Fact>
      </Facts>
    </Section>
  );
}

/** How well the skills fit, and whether the student may apply. Neither one changes the other. */
function TwoAnswers({ job, match }: { job: JobDetail; match: Match }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { eligibility } = match;
  const unmet = (job.requirements ?? []).filter(
    ({ state, is_optional: isOptional }) => state === "unmet" && !isOptional,
  ).length;
  return (
    <dl className="mt-5 grid gap-x-8 gap-y-5 sm:grid-cols-2">
      <div>
        <dt className="text-sm text-muted">{t("match.label")}</dt>
        <dd>
          <span className="flex items-baseline gap-3">
            <span className="font-mono text-2xl font-medium tabular-nums">
              {format.number(match.score)}
            </span>
            {match.level !== "ruled_out" && (
              <span className="font-medium">{t(`match.${match.level}`)}</span>
            )}
          </span>
          <ScoreMeter match={match} className="mt-2" />
          <span className="mt-2 block text-sm text-muted">{t(`match.${match.assessed_by}`)}</span>
        </dd>
      </div>
      {eligibility && (
        <div>
          <dt className="text-sm text-muted">{t("eligibility.label")}</dt>
          <dd className="text-sm">
            <EligibilityLabel eligibility={eligibility} className="mt-1 text-base font-medium" />
            <span className="mt-1 block text-muted">
              {eligibility === "not_eligible" && unmet > 0
                ? t("eligibility.unmet", { count: unmet })
                : t(`eligibility.${eligibility}Hint`)}
            </span>
          </dd>
        </div>
      )}
    </dl>
  );
}

function Listing({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  return (
    <>
      <div className="p-5 sm:px-6">
        <JobStatusLabel status={job.application ?? job.status} className="text-muted" />
        <h2 className="mt-2 pr-8 text-xl font-semibold tracking-tight text-balance wrap-anywhere">
          {job.title}
        </h2>
        <p className="mt-0.5 text-muted wrap-anywhere">{job.company || t("common.noCompany")}</p>
        <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 empty:hidden">
          <ListingNotes job={job} />
        </p>

        {job.match && <TwoAnswers job={job} match={job.match} />}

        {!job.is_official && job.url && (
          <p className="mt-5 max-w-prose text-sm text-muted">{t("job.notOfficial")}</p>
        )}
        <div className="mt-5 flex flex-wrap items-center gap-2">
          {job.url ? (
            <Button variant="primary" asChild>
              <a href={job.url} target="_blank" rel="noopener noreferrer nofollow">
                {t(job.is_official ? "job.openOfficial" : "common.openListing")}
                <ExternalLink aria-hidden />
                <span className="sr-only">({t("common.newTab")})</span>
              </a>
            </Button>
          ) : (
            <p className="text-sm text-muted">{t("job.noLink")}</p>
          )}
          <Button asChild>
            <Link to={`/cv?for=${job.id}`}>
              <FileText aria-hidden />
              {t("job.cv")}
            </Link>
          </Button>
        </div>
      </div>
      {job.requirements && job.requirements.length > 0 && (
        <Section title={t("requirements.title")}>
          <Requirements needs={job.requirements} />
        </Section>
      )}
      <Assessment job={job} />
      <ScoreParts job={job} />
      <Application job={job} />
      <Details job={job} />
      <Section title={t("job.description")}>
        {job.description ? (
          <p className="max-w-prose text-sm leading-relaxed wrap-anywhere whitespace-pre-line">
            {job.description}
          </p>
        ) : (
          <p className="text-sm text-muted">{t("job.noDescription")}</p>
        )}
      </Section>
    </>
  );
}

function PanelSkeleton() {
  return (
    <Loading>
      <div className="space-y-4 p-6">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-7 w-3/4" />
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    </Loading>
  );
}

/** One listing, opened from any page with `?job=12` in the address. */
export function JobPanel() {
  const { t } = useTranslation();
  const { id, close } = useJobPanel();
  const job = useJob(id);
  return (
    <Sheet
      isOpen={id !== null}
      onClose={close}
      side="right"
      title={job.data ? `${t("job.details")}: ${job.data.title}` : t("job.details")}
      className="w-full sm:max-w-xl"
    >
      <div className="min-h-0 grow overflow-y-auto overscroll-contain" key={id}>
        {job.data ? (
          <Listing job={job.data} />
        ) : job.error ? (
          <ErrorState error={job.error} onRetry={() => void job.refetch()} className="pt-28" />
        ) : (
          <PanelSkeleton />
        )}
      </div>
    </Sheet>
  );
}
