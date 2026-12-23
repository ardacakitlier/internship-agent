"""Decides which internships to offer. The assistant reports facts, these rules decide."""

from collections.abc import Callable
from typing import Literal, NamedTuple, Protocol

from .agenda import Interview
from .models import Assessment, Decision, Job
from .profile import WEEKDAYS, Profile
from .schedule import available_weekly_hours
from .store import StoredJob
from .texts import Texts
from .transit import CITY_CENTRE, Point
from .workplace import WorkPlan, is_same_address, work_plan

_COMFORTABLE_COMMUTE = 30  # minutes; longer trips cost points
_POINTS_PER_EXTRA_MINUTE = 0.5
_MOST_COMMUTE_POINTS = 15.0


class Commute(Protocol):
    def minutes_to(self, target: Point, from_campus: bool = False) -> int | None: ...


FindOffice = Callable[[str], Point | None]


class WeekFit(NamedTuple):
    fits: Literal["yes", "maybe", "no"]
    free: int  # hours left after classes and this trip
    most: int  # hours left when the office is as near as it can be
    total: int  # hours left after classes, before any trip


class Trip(NamedTuple):
    from_home: int | None = None
    from_campus: int | None = None
    is_exact: bool = False  # to the office itself, and not to the centre in its place
    office_days: int | None = None

    @property
    def beside_classes(self) -> int:
        """Minutes that a free stretch loses next to a class, when one goes there from class."""
        return (self.from_home if self.from_campus is None else self.from_campus) or 0

    @property
    def points(self) -> int:
        """What it takes off the score. A trip on two days a week costs less than one on five."""
        if not self.is_exact or self.from_home is None:
            return 0
        extra = max(0, self.from_home - _COMFORTABLE_COMMUTE)
        share = (self.office_days or len(WEEKDAYS)) / len(WEEKDAYS)
        return round(min(_MOST_COMMUTE_POINTS, extra * _POINTS_PER_EXTRA_MINUTE) * share)


def week_fit(profile: Profile, needed: int, trip: Trip) -> WeekFit:
    days = trip.office_days or len(WEEKDAYS)
    free = round(available_weekly_hours(profile, trip.beside_classes, days))
    # The trip to the centre is a guess, so without an address only the hours that are left
    # with no travel at all can rule a job out.
    total = round(available_weekly_hours(profile))
    most = free if trip.is_exact else total
    fits: Literal["yes", "maybe", "no"] = (
        "no" if needed > most else "maybe" if needed > free else "yes"
    )
    return WeekFit(fits, free, most, total)


def _office(job: Job, assessment: Assessment, find_office: FindOffice) -> Point | None:
    if job.lat is not None and job.lon is not None:
        return (job.lat, job.lon)
    return find_office(assessment.office_address) if assessment.office_address else None


def _trip(plan: WorkPlan, office: Point | None, profile: Profile, commute: Commute) -> Trip:
    if plan.place == "remote":
        return Trip()
    target = office or CITY_CENTRE
    return Trip(
        commute.minutes_to(target),
        commute.minutes_to(target, from_campus=True) if profile.campus else None,
        office is not None,
        plan.office_days,
    )


def trip_of(decision: Decision) -> Trip:
    """The trip that a stored decision was made with."""
    return Trip(
        decision.commute_minutes,
        decision.campus_minutes,
        decision.commute_is_exact,
        decision.office_days,
    )


def minutes_to(interview: Interview, stored: StoredJob) -> int | None:
    """From home to an interview. Known when it is at the address of the listing."""
    address = stored.assessment.office_address if stored.assessment else None
    decision = stored.decision
    if not (address and decision and decision.commute_is_exact):
        return None
    return decision.commute_minutes if is_same_address(interview.place, address) else None


def decide(
    job: Job,
    assessment: Assessment,
    profile: Profile,
    commute: Commute,
    find_office: FindOffice,
) -> Decision:
    text = Texts(profile.message_language)
    pros = list(assessment.reasons_for[:3])
    cons = list(assessment.reasons_against[:3])
    blockers: list[str] = []

    if not assessment.is_internship:
        blockers.append(text("not_internship"))

    for need in assessment.required_languages:
        if not profile.speaks(need.code, need.level):
            have = profile.languages.get(need.code.lower(), "-")
            blockers.append(
                text("language_gap", language=need.code.upper(), needed=need.level, have=have)
            )

    plan = work_plan(job)
    office = _office(job, assessment, find_office) if plan.place != "remote" else None
    trip = _trip(plan, office, profile, commute)
    minutes = trip.from_home
    if trip.is_exact and minutes is not None and minutes > profile.max_commute_minutes:
        blockers.append(text("too_far", minutes=minutes, limit=profile.max_commute_minutes))

    if assessment.runs_during_term is False:
        pros.append(text("summer_only"))
    elif assessment.weekly_hours is None:
        cons.append(text("hours_unknown"))
    else:
        needed = assessment.weekly_hours
        fits, free, most, total = week_fit(profile, needed, trip)
        # The trip is named when it costs hours. Otherwise the number would seem to contradict
        # the free hours of the profile.
        if fits == "no":
            key = "too_many_hours_with_trip" if most < total else "too_many_hours"
            blockers.append(text(key, needed=needed, free=most, total=total))
        elif fits == "maybe":
            cons.append(text("hours_depend_on_office", needed=needed, free=free, most=most))
        else:
            key = "fits_week_with_trip" if free < total else "fits_week"
            pros.append(text(key, needed=needed, free=free, total=total))

    score = max(0, min(100, assessment.skill_match) - trip.points)
    has_conflict = bool(blockers)
    if score < profile.min_score:
        blockers.append(text("low_score", score=score))

    return Decision(
        keep=not blockers,
        score=score,
        has_conflict=has_conflict,
        commute_minutes=minutes,
        commute_is_exact=trip.is_exact,
        campus_minutes=trip.from_campus,
        commute_points=trip.points,
        office=office,
        workplace=plan.place,
        office_days=plan.office_days,
        pros=pros,
        cons=blockers + cons,
        profile_key=profile.judging_key(),
    )
