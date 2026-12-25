import {
  Check,
  CircleDot,
  FileText,
  FileX,
  History,
  type LucideIcon,
  Minus,
  PenLine,
  Send,
  TriangleAlert,
  X,
} from "lucide-react";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ApiError, type CvView, isProfileMissing } from "@/api/client";
import { useCv } from "@/api/queries";
import { Command } from "@/components/command";
import { Page } from "@/components/page";
import { Panel } from "@/components/panel";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { JobLink } from "@/job/job-link";
import { JobStatusLabel } from "@/job/status";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";
import { useAddressFilters } from "@/lib/use-address-filters";

type Preview = CvView["preview"];
type Entry = Preview["education"];
type CvCheck = CvView["file"]["checks"][number];
type Advice = NonNullable<CvView["advice"]>[number];
type Version = CvView["versions"][number];
type Letter = CvView["letters"][number];
type Listing = CvView["listings"][number];

const PROGRAM = "internship-agent cv";
const FIRST = 6;

function PaperSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-4">
      <h4 className="border-b pb-0.5 font-semibold">{title}</h4>
      <div className="mt-2 space-y-3">{children}</div>
    </section>
  );
}

function PaperEntry({ entry }: { entry: Entry }) {
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h5 className="font-medium">{[entry.title, entry.place].filter(Boolean).join(", ")}</h5>
        <span className="text-sm text-muted">{entry.when}</span>
      </div>
      {entry.text && <p>{entry.text}</p>}
      {entry.points.length > 0 && (
        <ul className="list-disc pl-4">
          {entry.points.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      )}
      {entry.skills.length > 0 && (
        <p className="text-sm text-muted">Used: {entry.skills.join(", ")}</p>
      )}
      {entry.address && <p className="text-sm text-muted">{entry.address}</p>}
    </div>
  );
}

/** The words and the order of the PDF, with its English headings. The PDF has its own font. */
function Paper({ preview }: { preview: Preview }) {
  const { experience, projects, skills, languages, certificates } = preview;
  return (
    <article
      lang="en"
      className="paper mx-auto max-w-3xl border bg-card px-5 py-6 text-foreground wrap-anywhere shadow-overlay sm:px-10 sm:py-9"
    >
      <h3 className="text-2xl font-semibold tracking-tight">{preview.name}</h3>
      <p className="text-lg text-muted">{preview.title}</p>
      <ul className="mt-1.5 flex flex-wrap gap-1.5 text-sm text-muted">
        {preview.contact.map((kind) => (
          <li key={kind} className="rounded-sm border border-dashed border-border-strong px-1.5">
            {kind}
          </li>
        ))}
      </ul>
      {preview.summary && <p className="mt-3">{preview.summary}</p>}
      <PaperSection title="Education">
        <PaperEntry entry={preview.education} />
      </PaperSection>
      {experience.length > 0 && (
        <PaperSection title="Experience">
          {experience.map((entry, index) => (
            <PaperEntry key={index} entry={entry} />
          ))}
        </PaperSection>
      )}
      {projects.length > 0 && (
        <PaperSection title="Projects">
          {projects.map((entry, index) => (
            <PaperEntry key={index} entry={entry} />
          ))}
        </PaperSection>
      )}
      {skills.length > 0 && <PaperSection title="Skills">{skills.join(", ")}</PaperSection>}
      {languages.length > 0 && (
        <PaperSection title="Languages">{languages.join(", ")}</PaperSection>
      )}
      {certificates.length > 0 && (
        <PaperSection title="Certificates">
          <ul className="list-disc pl-4">
            {certificates.map((certificate) => (
              <li key={certificate}>{certificate}</li>
            ))}
          </ul>
        </PaperSection>
      )}
      {preview.consent && <p className="mt-5 text-xs text-muted">{preview.consent}</p>}
    </article>
  );
}

interface NoteProps {
  icon: LucideIcon;
  color?: string;
  children: ReactNode;
}

function Note({ icon: Icon, color = "text-muted", children }: NoteProps) {
  return (
    <p className="flex gap-2 text-sm">
      <Icon className={cn("mt-0.5 size-4 shrink-0", color)} aria-hidden />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

function PreviewPanel({ view }: { view: CvView }) {
  const { t } = useTranslation();
  const { preview, listing } = view;
  return (
    <Panel title={t("cv.preview")} hint={t(view.has_details ? "cv.sources" : "cv.onlyProfile")}>
      <div className="bg-background px-3 py-4 sm:p-6">
        <Paper preview={preview} />
      </div>
      <div className="space-y-3 border-t px-4 py-3">
        <Note icon={FileText}>
          {t("cv.pages", { count: preview.pages })} {t("cv.contactHidden")}
        </Note>
        {preview.left_out.length > 0 && (
          <Note icon={Minus}>{t("cv.leftOut", { projects: preview.left_out.join(", ") })}</Note>
        )}
        {preview.unprintable && (
          <Note icon={TriangleAlert} color="text-warning">
            {t("cv.unprintable", { letters: preview.unprintable })}
          </Note>
        )}
        <div className="space-y-1.5">
          <p className="text-sm">{t(listing ? "cv.buildFor" : "cv.build")}</p>
          <Command>
            {[PROGRAM, "build", listing?.job_id, "--open"].filter(Boolean).join(" ")}
          </Command>
        </div>
      </div>
    </Panel>
  );
}

const STATES: Record<CvCheck["state"], { icon: LucideIcon; color: string }> = {
  good: { icon: Check, color: "text-success" },
  warning: { icon: TriangleAlert, color: "text-warning" },
  problem: { icon: X, color: "text-error" },
};

const PARTS = [
  "name",
  "email",
  "phone",
  "other_email",
  "education",
  "experience",
  "skills",
] as const;

function CheckRow({ check }: { check: CvCheck }) {
  const { t } = useTranslation();
  const { icon, color } = STATES[check.state];
  const words = check.found.map((found) => {
    const part = PARTS.find((one) => one === found);
    return part ? t(`cv.part.${part}`) : found;
  });
  const result = check.state === "good" ? "good" : "bad";
  return (
    <li className="px-4 py-2">
      <Note icon={icon} color={color}>
        <span className="sr-only">{t(`cv.state.${check.state}`)}:</span>{" "}
        {t(`cv.check.${check.name}.${result}`, { found: words.join(", ") })}
      </Note>
    </li>
  );
}

/** What goes with the next application, which is not always what the preview shows. */
function FilePanel({ view }: { view: CvView }) {
  const { t } = useTranslation();
  const { file, listing } = view;
  const isGeneral = listing !== null && !file.is_for_listing;
  return (
    <Panel title={t("cv.file")} hint={t("cv.fileHint")}>
      <div className="space-y-2 border-b px-4 py-3">
        <p className="font-medium">
          {file.version === null
            ? t("cv.ownFile")
            : t(file.is_for_listing ? "cv.versionFor" : "cv.version", { number: file.version })}
        </p>
        {!file.exists && (
          <Note icon={FileX} color="text-warning">
            {t("cv.fileMissing")}
          </Note>
        )}
        {isGeneral && <p className="text-sm text-muted">{t("cv.notTailored")}</p>}
        {file.is_up_to_date === false && (
          <Note icon={History} color="text-warning">
            {t("cv.outdated")}
          </Note>
        )}
      </div>
      {file.checks.length > 0 && (
        <>
          <ul className="py-1.5">
            {file.checks.map((check) => (
              <CheckRow key={check.name} check={check} />
            ))}
          </ul>
          <p className="border-t px-4 py-3 text-sm text-muted">{t("cv.checksNote")}</p>
        </>
      )}
    </Panel>
  );
}

function AdviceRow({ advice }: { advice: Advice }) {
  const { t } = useTranslation();
  const { kind, is_optional: isOptional } = advice;
  const looks: { icon: LucideIcon; color: string } =
    kind === "shown"
      ? { icon: Check, color: "text-success" }
      : kind !== "missing"
        ? { icon: PenLine, color: "text-accent-text" }
        : isOptional
          ? { icon: Minus, color: "text-muted" }
          : { icon: X, color: "text-error" };
  return (
    <li className="px-4 py-2">
      <Note {...looks}>
        <span className="font-medium">{advice.options.join(t("job.or"))}</span>
        {isOptional && <span className="text-muted"> ({t("cv.optional")})</span>}
        <span className="block text-muted">
          {t(`cv.advise.${kind}`, {
            yours: advice.yours ?? "",
            word: advice.listing_word ?? "",
            where: advice.where.join(", "),
          })}
        </span>
      </Note>
    </li>
  );
}

function AdvicePanel({ listing, advice }: { listing: Listing; advice: Advice[] }) {
  const { t } = useTranslation();
  return (
    <Panel
      title={t("cv.advice")}
      hint={
        <>
          <JobLink id={listing.job_id} title={listing.title} />{" "}
          {listing.company || t("common.noCompany")}
        </>
      }
    >
      {advice.length === 0 ? (
        <p className="px-4 py-3 text-sm text-muted">{t("cv.noAdvice")}</p>
      ) : (
        <ul className="py-1.5">
          {advice.map((one) => (
            <AdviceRow key={one.options.join()} advice={one} />
          ))}
        </ul>
      )}
      <p className="border-t px-4 py-3 text-sm text-muted">{t("cv.adviceNote")}</p>
    </Panel>
  );
}

interface RowsProps<T> {
  items: T[];
  render: (item: T) => ReactNode;
}

/** The newest ones, and the rest when asked for. */
function Rows<T>({ items, render }: RowsProps<T>) {
  const { t } = useTranslation();
  const [isWhole, setIsWhole] = useState(false);
  return (
    <>
      <ul className="divide-y">{items.slice(0, isWhole ? undefined : FIRST).map(render)}</ul>
      {items.length > FIRST && !isWhole && (
        <div className="border-t px-4 py-3">
          <Button
            onClick={() => {
              setIsWhole(true);
            }}
          >
            {t("cv.showAll", { count: items.length })}
          </Button>
        </div>
      )}
    </>
  );
}

function ListingName({ listing }: { listing: Listing }) {
  const { t } = useTranslation();
  return (
    <>
      <JobLink id={listing.job_id} title={listing.title} />{" "}
      <span className="text-muted">{listing.company || t("common.noCompany")}</span>
    </>
  );
}

function VersionRow({ version }: { version: Version }) {
  const { t } = useTranslation();
  const format = useFormat();
  const about = version.kind === "own" ? "cv.ownCopy" : "cv.general";
  const others = version.sent_to.filter((one) => one.job_id !== version.listing?.job_id);
  return (
    <li className="space-y-1 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h3 className="font-medium">{t("cv.version", { number: version.number })}</h3>
        <time dateTime={version.saved_at} className="text-muted">
          {format.dateTime(version.saved_at)}
        </time>
      </div>
      <p>
        {version.listing ? (
          <>
            {t("cv.madeFor")} <ListingName listing={version.listing} />
          </>
        ) : (
          t(about)
        )}
      </p>
      {version.is_in_use && (
        <Note icon={CircleDot} color="text-accent-text">
          {t("cv.inUse")}
        </Note>
      )}
      {!version.exists && (
        <Note icon={FileX} color="text-warning">
          {t("cv.versionMissing")}
        </Note>
      )}
      {others.length < version.sent_to.length && <Note icon={Send}>{t("cv.sent")}</Note>}
      {others.length > 0 && (
        <div>
          <p className="text-muted">{t("cv.sentTo", { count: others.length })}</p>
          <ul className="mt-0.5 space-y-0.5">
            {others.map((listing) => (
              <li key={listing.job_id}>
                <ListingName listing={listing} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}

function VersionsPanel({ versions }: { versions: Version[] }) {
  const { t } = useTranslation();
  const newest = versions.find((one) => !one.listing && one.kind === "studio") ?? versions[0];
  return (
    <Panel
      title={t("cv.versions")}
      hint={newest && t("cv.versionsHint", { command: `${PROGRAM} use ${newest.number}` })}
    >
      {versions.length === 0 ? (
        <EmptyState icon={FileText} title={t("cv.noVersions")} hint={t("cv.noVersionsHint")} />
      ) : (
        <Rows
          items={versions}
          render={(version) => <VersionRow key={version.number} version={version} />}
        />
      )}
    </Panel>
  );
}

function LetterRow({ letter }: { letter: Letter }) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <li className="space-y-1 px-4 py-3 text-sm">
      <p>
        <ListingName listing={letter.listing} />
      </p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">
        {letter.state && <JobStatusLabel status={letter.state} className="text-foreground" />}
        {letter.cv_version !== null && (
          <span>{t("cv.withVersion", { number: letter.cv_version })}</span>
        )}
        {letter.changed_at && (
          <time dateTime={letter.changed_at} className="ml-auto">
            {format.dateTime(letter.changed_at)}
          </time>
        )}
      </div>
    </li>
  );
}

function LettersPanel({ letters }: { letters: Letter[] }) {
  const { t } = useTranslation();
  const [newest] = letters;
  return (
    <Panel
      title={t("cv.letters")}
      hint={
        newest && t("cv.lettersHint", { command: `${PROGRAM} letter ${newest.listing.job_id}` })
      }
    >
      {letters.length === 0 ? (
        <EmptyState icon={PenLine} title={t("cv.noLetters")} hint={t("cv.noLettersHint")} />
      ) : (
        <Rows
          items={letters}
          render={(letter) => <LetterRow key={letter.listing.job_id} letter={letter} />}
        />
      )}
    </Panel>
  );
}

function ListingChoice({ view }: { view: CvView }) {
  const { t } = useTranslation();
  const address = useAddressFilters();
  const { listing, listings } = view;
  const isOpen = listings.some((one) => one.job_id === listing?.job_id);
  const all = listing && !isOpen ? [listing, ...listings] : listings;
  return (
    <Select
      label={t("cv.for")}
      value={String(listing?.job_id ?? "all")}
      options={[
        { value: "all", label: t("cv.allListings") },
        ...all.map(({ job_id: id, title, company }) => ({
          value: String(id),
          label: [title, company].filter(Boolean).join(", "),
        })),
      ]}
      onChange={(value) => {
        address.change({ for: value === "all" ? null : value });
      }}
      isActive={listing !== null}
      className="max-w-full"
    />
  );
}

function Studio({ view }: { view: CvView }) {
  const { t } = useTranslation();
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <p className="max-w-prose">{t(view.listing ? "cv.introListing" : "cv.intro")}</p>
        <ListingChoice view={view} />
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
        <PreviewPanel view={view} />
        <div className="space-y-5">
          {view.listing && view.advice && (
            <AdvicePanel listing={view.listing} advice={view.advice} />
          )}
          <FilePanel view={view} />
        </div>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <VersionsPanel versions={view.versions} />
        <LettersPanel letters={view.letters} />
      </div>
    </>
  );
}

function Problem({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const { t } = useTranslation();
  const look = "rounded-lg border bg-card";
  if (isProfileMissing(error)) {
    return <EmptyState icon={FileText} title={t("errors.profile_missing")} className={look} />;
  }
  if (error instanceof ApiError && error.code === "job_not_found") {
    return (
      <EmptyState
        icon={FileText}
        title={t("errors.job_not_found")}
        action={
          <Button asChild>
            <Link to="/cv">{t("cv.allListings")}</Link>
          </Button>
        }
        className={look}
      />
    );
  }
  return <ErrorState error={error} onRetry={onRetry} className={look} />;
}

/** An address can be edited by hand, so only a number counts. */
function numberIn(text: string): number | undefined {
  return /^[1-9]\d{0,8}$/.test(text) ? Number(text) : undefined;
}

export function Component() {
  const address = useAddressFilters();
  const { data, error, refetch, isPlaceholderData } = useCv(numberIn(address.text("for")));
  return (
    <Page className={cn("transition-opacity duration-150", isPlaceholderData && "opacity-60")}>
      {data ? (
        <Studio view={data} />
      ) : error ? (
        <Problem error={error} onRetry={() => void refetch()} />
      ) : (
        <Loading>
          <Skeleton className="h-8 w-80 max-w-full" />
          <div className="mt-5 grid gap-5 lg:grid-cols-[3fr_2fr]">
            <Skeleton className="h-160 rounded-lg" />
            <Skeleton className="h-80 rounded-lg" />
          </div>
        </Loading>
      )}
    </Page>
  );
}
