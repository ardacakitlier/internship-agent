"""Decides which internships to offer. The assistant reports facts, these rules decide."""

from collections.abc import Callable
from typing import Protocol

from .models import CEFR_ORDER, Assessment, Decision, Job
from .profile import Profile
from .schedule import available_weekly_hours
from .texts import Texts
from .transit import CITY_CENTRE, Point

_COMFORTABLE_COMMUTE = 30  # minutes; longer trips cost points
_POINTS_PER_EXTRA_MINUTE = 0.5
_MOST_COMMUTE_POINTS = 15.0


class Commute(Protocol):
    def minutes_to(self, target: Point) -> int | None: ...


FindOffice = Callable[[str], Point | None]


def _office(job: Job, assessment: Assessment, find_office: FindOffice) -> Point | None:
    if job.lat is not None and job.lon is not None:
        return (job.lat, job.lon)
    return find_office(assessment.office_address) if assessment.office_address else None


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
        if profile.language_level(need.code) < CEFR_ORDER.index(need.level) + 1:
            have = profile.languages.get(need.code.lower(), "-")
            blockers.append(
                text("language_gap", language=need.code.upper(), needed=need.level, have=have)
            )

    minutes, is_exact = None, False
    if not job.is_remote:
        office = _office(job, assessment, find_office)
        minutes, is_exact = commute.minutes_to(office or CITY_CENTRE), office is not None
        if is_exact and minutes is not None and minutes > profile.max_commute_minutes:
            blockers.append(text("too_far", minutes=minutes, limit=profile.max_commute_minutes))

    if assessment.runs_during_term is False:
        pros.append(text("summer_only"))
    elif assessment.weekly_hours is None:
        cons.append(text("hours_unknown"))
    else:
        needed = assessment.weekly_hours
        free = round(available_weekly_hours(profile, minutes or 0))
        # The trip to the centre is a guess, so without an address only the hours that are left
        # with no travel at all can rule a job out.
        most = free if is_exact else round(available_weekly_hours(profile))
        if needed > most:
            blockers.append(text("too_many_hours", needed=needed, free=most))
        elif needed > free:
            cons.append(text("hours_depend_on_office", needed=needed, free=free, most=most))
        else:
            pros.append(text("fits_week", needed=needed, free=free))

    score = float(max(0, min(100, assessment.skill_match)))
    if is_exact and minutes is not None:
        extra = max(0, minutes - _COMFORTABLE_COMMUTE)
        score -= min(_MOST_COMMUTE_POINTS, extra * _POINTS_PER_EXTRA_MINUTE)
    has_conflict = bool(blockers)
    if score < profile.min_score:
        blockers.append(text("low_score", score=round(score)))

    return Decision(
        keep=not blockers,
        score=round(score),
        has_conflict=has_conflict,
        commute_minutes=minutes,
        commute_is_exact=is_exact,
        pros=pros,
        cons=blockers + cons,
    )
