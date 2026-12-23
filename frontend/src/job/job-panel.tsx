import {
  Check,
  CircleQuestionMark,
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
import type { ApplicationDetail, JobDetail } from "@/api/client";
import { useJob } from "@/api/queries";
import { Fact, Facts } from "@/components/panel";
import { ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { NotRecorded, SourceName, Unknown, WeeklyTravel, WorkText } from "./facts";
import { InterviewFacts } from "./interview";
import { ScoreMeter } from "./score";
import { JobStatusIcon, JobStatusLabel } from "./status";
import { useJobPanel } from "./use-job-panel";

type Verdict = "yes" | "maybe" | "no" | "unknown";
type Judged = [Verdict, string];
type Need = NonNullable<JobDetail["skills"]>[number];

const VERDICTS: Record<Verdict, { icon: LucideIcon; color: string }> = {
  yes: { icon: Check, color: "text-success" },
  maybe: { icon: CircleQuestionMark, color: "text-warning" },
  no: { icon: X, color: "text-error" },
  unknown: { icon: CircleQuestionMark, color: "text-muted" },
};

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t px-5 py-5 sm:px-6">
      <h3 className="mb-3 font-medium">{title}</h3>
      {children}
    </section>
  );
}

function FitRow({ name, items }: { name: string; items: Judged[] }) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-[5.5rem_1fr] gap-x-3 py-2">
      <dt className="text-sm text-muted">{name}</dt>
      <dd className="space-y-1">
        {items.map(([verdict, text], index) => {
          const { icon: Icon, color } = VERDICTS[verdict];
          return (
            <span key={index} className="flex gap-2 text-sm">
              <Icon className={cn("mt-0.5 size-4 shrink-0", color)} aria-hidden />
              <span className="sr-only">{t(`job.fits.${verdict}`)}:</span>
              <span className="min-w-0">{text}</span>
            </span>
          );
        })}
      </dd>
    </div>
  );
}

/** Words for what the API judged. Nothing is compared or added up here. */
function useFitRows(job: JobDetail): { name: string; items: Judged[] }[] {
  const { t } = useTranslation();
  const format = useFormat();
  const { fit, commute, weekly_hours: needed } = job;
  const hours = fit && { free: fit.free_weekly_hours, total: fit.weekly_hours_before_commute };
  /** The profile page shows the hours before any trip, so a smaller number is explained. */
  const costsHours = hours !== null && hours.free < hours.total;

  function week(): Judged {
    if (job.season === "summer") return ["yes", t("job.weekSummer")];
    if (needed === null) {
      if (!hours) return ["unknown", t("job.weekUnknownFree")];
      return ["unknown", t(costsHours ? "job.weekUnknownTrip" : "job.weekUnknown", hours)];
    }
    if (!fit) return ["unknown", t("common.hoursPerWeek", { count: needed })];
    if (fit.hours === "maybe") return ["maybe", t("job.weekMaybe", { needed })];
    const text = t(costsHours ? "job.weekFreeTrip" : "job.weekFree", { needed, ...hours });
    return [fit.hours ?? "unknown", text];
  }

  function trip(): Judged {
    if (job.workplace === "remote") return ["yes", t("job.commuteRemote")];
    if (!commute) return ["unknown", t("job.commuteUnknown")];
    const { minutes } = commute;
    if (!commute.is_exact) return ["unknown", t("job.commuteCentre", { minutes })];
    if (!fit) return ["unknown", t("job.commuteOnly", { minutes })];
    const text = t("job.commuteExact", { minutes, limit: fit.max_commute_minutes });
    return [fit.commute ?? "unknown", text];
  }

  const languages = (job.languages ?? []).map((need): Judged => {
    const words = { language: format.language(need.code), level: need.level };
    const text = need.yours
      ? t("job.languageMet", { ...words, yours: need.yours })
      : t("job.languageMissing", words);
    return [need.is_met ? "yes" : "no", text];
  });

  return [
    { name: t("job.week"), items: [week()] },
    { name: t("job.commute"), items: [trip()] },
    {
      name: t("job.languages"),
      items: languages.length > 0 ? languages : [["unknown", t("job.languagesNone")]],
    },
  ];
}

/** A listing that wants 'Java or Kotlin' is content with either one. */
function SkillNeeds({ needs, title }: { needs: Need[]; title?: string }) {
  const { t } = useTranslation();
  if (needs.length === 0) return null;
  return (
    <div>
      {title && <p className="text-sm text-muted">{title}</p>}
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {needs.map(({ options, yours, is_optional: isOptional }) => {
          const Icon = yours ? Check : isOptional ? Minus : X;
          const color = yours ? "text-success" : isOptional ? "text-muted" : "text-error";
          return (
            <li key={options.join()} className="flex gap-1.5 text-sm">
              <Icon className={cn("mt-0.5 size-4 shrink-0", color)} aria-hidden />
              <span>
                {options.join(t("job.or"))}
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

/** The sum that the agent worked out, one line for each part. */
function ScoreParts({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { score, match } = job;
  if (!score || !match) return null;
  const { keywords } = score;
  const lists = keywords && {
    skills: keywords.skills.join(", ") || t("job.scoreNone"),
    interests: keywords.interests.join(", ") || t("job.scoreNone"),
  };
  return (
    <Section title={t("job.score")}>
      <Facts className="-mx-4 -my-2.5">
        <Fact name={t("job.scoreSkills")}>{format.number(score.skills)}</Fact>
        <Fact name={t("job.scoreTrip")}>
          {score.commute > 0
            ? t("commute.pointsOff", { count: score.commute })
            : t("commute.noPoints")}
        </Fact>
        <Fact name={t("match.label")}>{format.number(match.score)}</Fact>
        <Fact name={t("job.scoreMinimum")}>{format.number(score.minimum)}</Fact>
      </Facts>
      <p className="mt-4 text-sm text-muted">
        {match.assessed_by === "ai" && t("job.scoreByAi")}
        {match.assessed_by === "rules" &&
          (keywords
            ? t("job.scoreByRules", {
                start: keywords.start,
                perSkill: keywords.per_skill,
                perInterest: keywords.per_interest,
                most: keywords.most,
                ...lists,
              })
            : t("job.scoreOutdated"))}
      </p>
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
  const rows = useFitRows(job);
  if (!job.match) {
    return (
      <Section title={t("job.fit")}>
        <p className="text-sm text-muted">{t("job.notAssessed")}</p>
      </Section>
    );
  }
  return (
    <Section title={t("job.fit")}>
      <dl className="-my-2 divide-y">
        {rows.map((row) => (
          <FitRow key={row.name} {...row} />
        ))}
        {job.skills && <SkillsRow needs={job.skills} />}
      </dl>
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

/** Whether the last email left, why not, and what helps. */
function Attempt({ application }: { application: ApplicationDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { state, problem, attempted_at: at, is_retry_safe: isSafe } = application;
  if (isSafe === null) return null;
  const next = state === "sending" || state === "unconfirmed" ? state : (problem ?? "unknown");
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
      {application?.channel && (
        <p className="mt-3 text-sm">
          <span className="text-muted">{t("job.channel")}</span>{" "}
          {t(`channel.${application.channel}`)}
        </p>
      )}
      {application && application.cv_version !== null && (
        <p className="mt-1 text-sm">
          <span className="text-muted">{t("nav.cv")}</span>{" "}
          {t("cv.version", { number: application.cv_version })}
        </p>
      )}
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

function Listing({ job }: { job: JobDetail }) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <>
      <div className="p-5 sm:px-6">
        <JobStatusLabel status={job.application ?? job.status} className="text-muted" />
        <h2 className="mt-2 pr-8 text-xl font-semibold tracking-tight text-balance wrap-anywhere">
          {job.title}
        </h2>
        <p className="mt-0.5 text-muted wrap-anywhere">{job.company || t("common.noCompany")}</p>

        {job.match && (
          <div className="mt-5">
            <div className="flex items-baseline gap-3">
              <span className="font-mono text-2xl font-medium tabular-nums">
                {format.number(job.match.score)}
              </span>
              <span className="font-medium">{t(`match.${job.match.level}`)}</span>
              <span className="ml-auto text-sm text-muted">
                {t(`match.${job.match.assessed_by}`)}
              </span>
            </div>
            <ScoreMeter match={job.match} className="mt-2" />
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-2">
          {job.url ? (
            <Button variant="primary" asChild>
              <a href={job.url} target="_blank" rel="noopener noreferrer nofollow">
                {t("common.openListing")}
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
