import { MapPin, Route } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { type CommuteView, isProfileMissing } from "@/api/client";
import { useCommute, useHealth } from "@/api/queries";
import { Page } from "@/components/page";
import { Fact, Panel } from "@/components/panel";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { NotRecorded, Unknown, WeeklyTravel, WorkText } from "@/job/facts";
import { JobLink } from "@/job/job-link";
import { cn } from "@/lib/cn";
import { useFormat } from "@/lib/format";

type City = NonNullable<CommuteView["map"]>;
type Group = CommuteView["groups"][number];
type Trip = CommuteView["trips"][number];
type Spot = CommuteView["spots"][number];

/** One hue, from strong to faint. Names of districts must stay readable on all of them. */
const SHADES = [0.62, 0.46, 0.32, 0.2, 0.1];

function useBandName(bands: City["bands"]) {
  const { t } = useTranslation();
  return (index: number) => {
    const to = bands[index]?.up_to ?? null;
    const from = bands[index - 1]?.up_to ?? null;
    if (from === null) return t("commute.upTo", { minutes: to });
    return to === null ? t("commute.over", { minutes: from }) : t("commute.between", { from, to });
  };
}

function Comparison({ view }: { view: CommuteView }) {
  const { t } = useTranslation();
  return (
    <Panel title={t("commute.compare")} hint={t("commute.compareHint")}>
      <ul className="grid gap-px bg-border sm:grid-cols-3">
        {view.groups.map((group) => (
          <li key={group.workplace} className="row-span-5 grid grid-rows-subgrid">
            <GroupFacts group={group} />
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function GroupFacts({ group }: { group: Group }) {
  const { t } = useTranslation();
  const format = useFormat();
  const { workplace, jobs, minutes, weekly_hours: hours, points } = group;
  const isRemote = workplace === "remote";
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 bg-card px-4 py-3">
        <h3 className="font-medium">{t(`work.${workplace}`)}</h3>
        {jobs > 0 ? (
          <Link
            to={`/discover?match=open&work=${workplace}`}
            className="text-sm font-medium text-accent-text underline-offset-4 hover:underline"
          >
            {t("discover.count", { count: jobs })}
          </Link>
        ) : (
          <span className="text-sm text-muted">{t("discover.count", { count: jobs })}</span>
        )}
      </div>
      <dl className="contents [&>div]:bg-card">
        <Fact name={t("match.strong")}>{format.number(group.strong_matches)}</Fact>
        <Fact name={t("commute.oneWay")}>
          {isRemote && t("commute.noTrip")}
          {!isRemote && (minutes === null ? <Unknown /> : t("common.minutes", { count: minutes }))}
        </Fact>
        <Fact name={t("commute.onTheWay")}>
          {isRemote && t("commute.noTrip")}
          {!isRemote && (hours === null ? <Unknown /> : t("commute.week", { hours }))}
        </Fact>
        <Fact name={t("commute.score")}>
          {isRemote || points === 0 ? t("commute.noPoints") : null}
          {!isRemote && points === null && (minutes === null ? <Unknown /> : <NotRecorded />)}
          {!isRemote && points !== null && points > 0 && t("commute.pointsOff", { count: points })}
        </Fact>
      </dl>
    </>
  );
}

const square = ([x, y]: [number, number]) => `M${x} ${y}h1v1h-1z`;

function CityMap({ city, spots, active, onPoint }: MapProps) {
  const { t } = useTranslation();
  const bandName = useBandName(city.bands);
  const at = ({ x, y }: { x: number; y: number }) => ({
    left: `${(x / city.width) * 100}%`,
    top: `${(y / city.height) * 100}%`,
  });
  return (
    <figure className="mx-auto max-w-2xl p-4">
      <figcaption className="mb-4">
        <p className="text-sm text-muted">{t("commute.legend")}</p>
        <ul className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
          {city.bands.map((_, index) => (
            <li key={index} className="flex items-center gap-1.5">
              <svg viewBox="0 0 1 1" className="size-3.5 rounded-sm border" aria-hidden>
                <rect width="1" height="1" className="fill-chart-1" fillOpacity={SHADES[index]} />
              </svg>
              {bandName(index)}
            </li>
          ))}
        </ul>
      </figcaption>
      <div className="relative">
        <svg
          viewBox={`0 0 ${city.width} ${city.height}`}
          role="img"
          aria-label={t("commute.mapLabel")}
          className="block w-full"
        >
          {city.bands.map((band, index) => (
            <path
              key={index}
              d={band.squares.map(square).join("")}
              shapeRendering="crispEdges"
              className="fill-chart-1"
              fillOpacity={SHADES[index]}
            >
              <title>{bandName(index)}</title>
            </path>
          ))}
          <polyline
            points={city.river.map((point) => point.join(",")).join(" ")}
            className="pointer-events-none fill-none stroke-chart-2/60"
            strokeWidth={0.8}
            strokeLinejoin="round"
          />
        </svg>
        {/* Over the drawing and not in it, so that the letters keep their size on every screen. */}
        <div aria-hidden>
          {city.districts.map((district) => (
            <span
              key={district.name}
              className="pointer-events-none absolute -translate-x-1/2 translate-y-3 text-[0.6875rem] leading-none whitespace-nowrap [text-shadow:0_0_3px_var(--card),0_0_3px_var(--card)] sm:text-xs"
              style={at(district)}
            >
              {district.name}
            </span>
          ))}
          {spots.map((spot) => (
            <span
              key={spot.number}
              className={cn(
                "absolute -translate-1/2 transition-transform duration-150",
                active === spot.number && "z-10 scale-130",
              )}
              style={at(spot)}
              onMouseEnter={() => {
                onPoint(spot.number);
              }}
              onMouseLeave={() => {
                onPoint(null);
              }}
            >
              <SpotNumber number={spot.number} isActive={active === spot.number} />
            </span>
          ))}
        </div>
      </div>
    </figure>
  );
}

interface MapProps {
  city: City;
  spots: Spot[];
  active: number | null;
  onPoint: (spot: number | null) => void;
}

function SpotNumber({ number, isActive }: { number: number; isActive: boolean }) {
  return (
    <span
      className={cn(
        "flex h-5 min-w-5 items-center justify-center rounded-full px-1 font-mono text-xs font-medium ring-2 ring-card",
        isActive ? "bg-accent text-on-accent" : "bg-foreground text-background",
      )}
    >
      {number}
    </span>
  );
}

function TripRow({ trip, isActive, hasMap }: { trip: Trip; isActive: boolean; hasMap: boolean }) {
  const { t } = useTranslation();
  const { commute } = trip;
  return (
    <div className="flex gap-3">
      {hasMap && (
        <span className="w-6 shrink-0 pt-0.5">
          {trip.spot === null ? (
            <MapPin className="mx-auto size-4 text-muted" aria-label={t("commute.offMap")} />
          ) : (
            <>
              <span className="sr-only">{t("commute.spot")} </span>
              <SpotNumber number={trip.spot} isActive={isActive} />
            </>
          )}
        </span>
      )}
      <div className="min-w-0 grow">
        <div className="flex items-baseline justify-between gap-4">
          <JobLink id={trip.job_id} title={trip.title} isRow className="min-w-0" />
          <span className="shrink-0 text-sm font-medium">
            {t("common.minutes", { count: commute.minutes })}
          </span>
        </div>
        <p className="text-sm text-muted wrap-anywhere">{trip.company || t("common.noCompany")}</p>
        <p className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-sm text-muted">
          <span className="text-foreground">
            <WorkText job={trip} />
          </span>
          {commute.campus_minutes !== null && (
            <span>{t("commute.campusMinutes", { count: commute.campus_minutes })}</span>
          )}
          {commute.weekly_hours !== null && (
            <span>
              <WeeklyTravel commute={commute} />
            </span>
          )}
          {commute.points !== null && commute.points > 0 && (
            <span>{t("commute.pointsOff", { count: commute.points })}</span>
          )}
        </p>
      </div>
    </div>
  );
}

function Places({ view }: { view: CommuteView }) {
  const { t } = useTranslation();
  const [active, setActive] = useState<number | null>(null);
  const { data: health } = useHealth();
  const { map, trips, without_address: unknown, outdated } = view;
  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Panel
        title={t("commute.map")}
        hint={t(health?.is_demo ? "commute.mapHintDemo" : "commute.mapHint")}
        className="lg:sticky lg:top-20"
      >
        {map ? (
          <CityMap city={map} spots={view.spots} active={active} onPoint={setActive} />
        ) : (
          <EmptyState icon={Route} title={t("commute.noMap")} hint={t("commute.noMapHint")} />
        )}
      </Panel>
      <Panel
        title={t("commute.trips")}
        hint={t(view.knows_campus ? "commute.tripsHint" : "commute.noCampusHint", {
          minutes: view.max_minutes,
        })}
      >
        {trips.length === 0 ? (
          <EmptyState icon={MapPin} title={t("commute.noTrips")} hint={t("commute.noTripsHint")} />
        ) : (
          <ol className="divide-y">
            {trips.map((trip) => (
              <li
                key={trip.job_id}
                className="relative px-4 py-3 transition-colors duration-150 hover:bg-hover"
                onMouseEnter={() => {
                  setActive(trip.spot);
                }}
                onMouseLeave={() => {
                  setActive(null);
                }}
                onFocus={() => {
                  setActive(trip.spot);
                }}
                onBlur={() => {
                  setActive(null);
                }}
              >
                <TripRow
                  trip={trip}
                  hasMap={map !== null}
                  isActive={trip.spot !== null && trip.spot === active}
                />
              </li>
            ))}
          </ol>
        )}
        {outdated > 0 && (
          <p className="border-t px-4 py-3 text-sm text-muted">
            {t("commute.outdated", { count: outdated })}
          </p>
        )}
        {unknown > 0 && (
          <p className="border-t px-4 py-3 text-sm text-muted">
            {t("commute.withoutAddress", { count: unknown })}
          </p>
        )}
      </Panel>
    </div>
  );
}

export function Component() {
  const { data, error, refetch } = useCommute();
  const { t } = useTranslation();

  if (error && !data) {
    return (
      <Page>
        {isProfileMissing(error) ? (
          <EmptyState
            icon={Route}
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
        <>
          <Comparison view={data} />
          <Places view={data} />
        </>
      ) : (
        <Loading>
          <Skeleton className="h-52 rounded-lg" />
          <div className="mt-5 grid gap-5 lg:grid-cols-2">
            <Skeleton className="h-120 rounded-lg" />
            <Skeleton className="h-120 rounded-lg" />
          </div>
        </Loading>
      )}
    </Page>
  );
}
