"""Decides which internships to offer. The assistant reports facts, these rules decide."""

from collections.abc import Callable
from typing import Protocol

from .agenda import Interview
from .eligibility import Trip, check, eligibility
from .models import Assessment, Decision, Job
from .profile import WEEKDAYS, Profile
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


def _points(trip: Trip) -> int:
    """What it takes off the score. A trip on two days a week costs less than one on five."""
    if not trip.is_exact or trip.from_home is None:
        return 0
    extra = max(0, trip.from_home - _COMFORTABLE_COMMUTE)
    share = (trip.office_days or len(WEEKDAYS)) / len(WEEKDAYS)
    return round(min(_MOST_COMMUTE_POINTS, extra * _POINTS_PER_EXTRA_MINUTE) * share)


def _office(job: Job, assessment: Assessment, find_office: FindOffice) -> Point | None:
    if job.lat is not None and job.lon is not None:
        return (job.lat, job.lon)
    return find_office(assessment.office_address) if assessment.office_address else None


def _trip(plan: WorkPlan, office: Point | None, profile: Profile, commute: Commute) -> Trip:
    if plan.place == "remote":
        return Trip(is_remote=True)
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
        decision.workplace == "remote",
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
    by_rules: bool = False,
) -> Decision:
    """The score says how well the skills fit. Whether the student may apply is another question,
    and `eligibility.py` answers it."""
    text = Texts(profile.message_language)
    plan = work_plan(job)
    office = _office(job, assessment, find_office) if plan.place != "remote" else None
    trip = _trip(plan, office, profile, commute)
    points = _points(trip)
    score = max(0, min(100, assessment.skill_match) - points)

    checks = check(job, assessment, profile, trip, by_rules)
    unmet = [one for one in checks if one.state == "unmet" and not one.is_optional]
    blockers = [one.say(text) for one in unmet]
    if score < profile.min_score:  # Not worth an offer. It does not close the listing.
        blockers.append(text("low_score", score=score))
    # What is met is on the page. Here, only the week is worth a line.
    pros = [one.say(text) for one in checks if one.kind == "time" and one.state == "met"]
    questions = [
        one.say(text)
        for one in checks
        if not one.is_optional
        and (one.state == "unclear" or (one.kind == "time" and one.state == "not_stated"))
    ]
    keep = not blockers
    return Decision(
        keep=keep,
        score=score,
        has_conflict=bool(unmet),
        is_doubtful=bool(unmet) and not by_rules and all(one.is_only_in_text for one in unmet),
        by_rules=by_rules,
        commute_minutes=trip.from_home,
        commute_is_exact=trip.is_exact,
        campus_minutes=trip.from_campus,
        commute_points=points,
        office=office,
        workplace=plan.place,
        office_days=plan.office_days,
        pros=assessment.reasons_for[:3] + pros,
        cons=blockers + assessment.reasons_against[:3] + questions,
        eligibility=eligibility(checks),
        profile_key=profile.judging_key(),
    )
