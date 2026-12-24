"""Compares what a listing demands with the student: may they apply, and why (not)?

This says nothing about skills. A listing can fit perfectly and still be closed to the student. The
decision and the pages use the same function, so both always give the same reasons.
"""

from collections.abc import Sequence
from typing import Any, Literal, NamedTuple

from .models import Assessment, Cefr, Eligibility, Job
from .profile import WEEKDAYS, Profile
from .requirements import (
    BREAK_MONTHS,
    FULL_TIME_HOURS,
    DateRange,
    Dates,
    LanguageDemand,
    Requirements,
    Season,
    Stated,
    Status,
    StudyYears,
    dates_in,
    read,
)
from .schedule import available_weekly_minutes
from .texts import Texts

# Part-time without a number is measured as half of full-time.
_USUAL_PART_TIME_HOURS = 20
# This much is asked for in the summer or for a time that can be agreed on. A listing with fewer
# hours is meant for students in term.
_NEARLY_FULL_TIME_HOURS = 35
# Enough to work in a language when the listing demands it without a level.
_WORKING_LEVEL: Cefr = "B2"

CheckKind = Literal[
    "internship", "time", "period", "flexible", "status", "year", "graduation", "language",
    "commute",
]  # fmt: skip
# 'unclear': the listing leaves open whether the student meets it. 'info' is no demand.
CheckState = Literal["met", "unmet", "unclear", "not_stated", "info"]


class WeekFit(NamedTuple):
    fits: Literal["yes", "maybe", "no"]
    free: float  # hours left after classes and this trip
    most: float  # hours left when the office is as near as it can be
    total: float  # hours left after classes, before any trip


class Trip(NamedTuple):
    from_home: int | None = None
    from_campus: int | None = None
    is_exact: bool = False  # to the office itself, and not to the centre in its place
    office_days: int | None = None
    is_remote: bool = False

    @property
    def beside_classes(self) -> int:
        """Minutes that a free stretch loses next to a class, when one goes there from class."""
        return (self.from_home if self.from_campus is None else self.from_campus) or 0


class Check(NamedTuple):
    kind: CheckKind
    state: CheckState
    key: str  # of the text
    values: dict[str, object] = {}  # noqa: RUF012
    quote: str = ""  # what the listing says, in its own words
    is_optional: bool = False
    # The assistant did not report it. Only the fixed rules read it in the text.
    is_only_in_text: bool = False

    def say(self, texts: Texts) -> str:
        return texts(self.key, **{name: _say(texts, value) for name, value in self.values.items()})


class _Language(NamedTuple):
    code: str
    level: str | None


def _say(texts: Texts, value: object) -> object:
    match value:
        case float():
            return texts.hours(value)
        case Dates():
            return texts.months(value.year, value.first_month, value.last_month)
        case _Language(code, level):
            name = texts.language(code)
            return f"{name} {level}" if level else texts("language_any_level", language=name)
        case _:
            return value


def week_fit(profile: Profile, needed: int, trip: Trip) -> WeekFit:
    days = trip.office_days or len(WEEKDAYS)
    free = available_weekly_minutes(profile, trip.beside_classes, days)
    # The trip to the centre is a guess, so without an address only the hours that are left
    # with no travel at all can rule a job out.
    total = available_weekly_minutes(profile)
    most = free if trip.is_exact else total
    # To the minute: 23 h 45 min are not 24 h, whatever they are rounded to.
    fits: Literal["yes", "maybe", "no"] = (
        "no" if needed * 60 > most else "maybe" if needed * 60 > free else "yes"
    )
    return WeekFit(fits, free / 60, most / 60, total / 60)


def check(
    job: Job, assessment: Assessment, profile: Profile, trip: Trip, by_rules: bool
) -> list[Check]:
    """Everything that decides whether the student may apply, in the order of the page.

    What the AI read counts more than the fixed rules, which add what it is not asked about.
    """
    stated = read(job)
    checks: list[Check] = []
    if not assessment.is_internship:
        checks.append(Check("internship", "unmet", "not_internship"))
    checks += _working_time(stated, assessment, profile, trip)
    checks += _studies(stated, profile)
    checks += _languages(stated, assessment, profile, by_rules)
    checks.append(_commute(profile, trip))
    return checks


def eligibility(checks: Sequence[Check]) -> Eligibility:
    """Only what is certain rules a listing out. A wish never does."""
    states = {(one.kind, one.state) for one in checks if not one.is_optional}
    if any(state == "unmet" for _, state in states):
        return "not_eligible"
    if any(state == "unclear" for _, state in states):
        return "conditional"
    # The hours decide whether an internship is possible beside classes.
    return "unknown" if ("time", "not_stated") in states else "eligible"


# --- Time ---


class _Hours(NamedTuple):
    number: int
    words: str
    quote: str = ""
    is_only_in_text: bool = False


def _working_time(
    stated: Requirements, assessment: Assessment, profile: Profile, trip: Trip
) -> list[Check]:
    in_term = assessment.runs_during_term
    season = stated.season if in_term is None else "term" if in_term else "summer"
    checks = [_time(stated, _hours(stated, assessment), season, profile, trip)]
    if (stated.months or stated.period) and season == stated.season:
        checks.append(_period(stated))
    if flexible := stated.flexible_hours:
        checks.append(Check("flexible", "info", "flexible_hours", quote=flexible.quote))
    return checks


def _hours(stated: Requirements, assessment: Assessment) -> _Hours | None:
    """The fewest hours a week that are accepted. None when the listing gives no number."""
    in_text, reported = stated.weekly_hours, assessment.weekly_hours
    if reported is not None:
        is_same = in_text is not None and in_text.value == reported
        return _Hours(reported, str(reported), in_text.quote if in_text and is_same else "")
    if in_text:
        return _Hours(in_text.value, str(in_text.value), in_text.quote, True)
    if stated.working_time and stated.working_time.value == "full":
        return _Hours(FULL_TIME_HOURS, f"~{FULL_TIME_HOURS}", stated.working_time.quote, True)
    return None


def _time(
    stated: Requirements,
    hours: _Hours | None,
    season: Season | None,
    profile: Profile,
    trip: Trip,
) -> Check:
    if season == "summer":  # No classes, so the week does not matter.
        source = stated.period or stated.working_time
        return Check("time", "met", "summer_only", quote=source.quote if source else "")
    week = week_fit(profile, hours.number if hours else _USUAL_PART_TIME_HOURS, trip)
    if hours is None:
        if stated.working_time is None:
            return Check("time", "not_stated", "hours_unknown", {"free": week.free})
        state: CheckState = "met" if week.fits == "yes" else "unclear"
        quote = stated.working_time.quote
        return Check("time", state, "part_time", {"free": week.free}, quote)

    values: dict[str, object] = {"needed": hours.words, "total": week.total}
    if week.fits == "maybe":
        values |= {"free": week.free, "most": week.most}
        return Check("time", "unclear", "hours_depend_on_office", values, hours.quote)
    # The trip is named when it costs hours. Otherwise the number would seem to contradict the
    # free hours of the profile.
    values["free"] = week.free if week.fits == "yes" else week.most
    with_trip = "_with_trip" if values["free"] != week.total else ""
    if week.fits == "yes":
        return Check("time", "met", f"fits_week{with_trip}", values, hours.quote)
    if season is None and hours.number >= _NEARLY_FULL_TIME_HOURS:
        # Nobody studies and works full-time, so a listing for students may mean the summer.
        return Check("time", "unclear", "hours_only_in_summer", values, hours.quote)
    key = f"too_many_hours{with_trip}"
    return Check("time", "unmet", key, values, hours.quote, is_only_in_text=hours.is_only_in_text)


def _period(stated: Requirements) -> Check:
    source = stated.months or stated.period
    assert source is not None
    if stated.months is None:
        key = "period_summer" if stated.season == "summer" else "period_term"
        return Check("period", "info", key, quote=source.quote)
    months = round(stated.months.value, 1)
    if stated.season is None:
        key = "period_longer_than_break" if months > BREAK_MONTHS else "period_open"
    else:
        key = f"period_{stated.season}_months"
    return Check("period", "info", key, {"months": months}, source.quote)


# --- Studies ---


_STATUS: dict[Status, CheckState] = {
    "student": "met", "either": "met", "graduate": "unmet", "degree": "unclear",
}  # fmt: skip


def _studies(stated: Requirements, profile: Profile) -> list[Check]:
    checks: list[Check] = []
    if source := stated.status:
        checks.append(_in_text("status", _STATUS[source.value], f"status_{source.value}", source))
    if stated.years:
        checks.append(_year(stated.years, profile.education.year))
    if stated.graduation:
        checks.append(_graduation(stated.graduation, profile.education.graduation))
    return checks


def _in_text(
    kind: CheckKind, state: CheckState, key: str, source: Stated[Any], **values: object
) -> Check:
    return Check(kind, state, key, values, source.quote, source.is_optional, True)


def _year(source: Stated[StudyYears], yours: int) -> Check:
    years = source.value
    state = _compare_years(years, yours)
    if years.from_the_end:
        key = "year_final" if years.from_the_end == 1 else "year_penultimate"
        return _in_text("year", state, key, source, yours=yours)
    if years.is_completed:
        return _in_text("year", state, "year_completed", source, count=years.first - 1, yours=yours)
    is_one = years.last == years.first
    key = "year_exact" if is_one else "year_range" if years.last else "year_from"
    return _in_text("year", state, key, source, first=years.first, last=years.last, yours=yours)


def _compare_years(years: StudyYears, yours: int) -> CheckState:
    if yours < years.first:
        # Who is in the 2nd year may have completed it when the internship starts.
        return "unclear" if years.is_completed and yours == years.first - 1 else "unmet"
    if years.last is not None and yours > years.last:
        return "unmet"
    # How many years the degree takes is not in the profile.
    return "unclear" if years.from_the_end else "met"


def _graduation(source: Stated[DateRange], graduation: str) -> Check:
    first, last = source.value
    if first and last:
        key = "graduation_in" if first == last else "graduation_between"
    else:
        key = "graduation_from" if first else "graduation_until"
    yours = next(iter(dates_in(graduation)), None)
    if yours is None:
        return _in_text("graduation", "unclear", f"{key}_unknown", source, first=first, last=last)
    starts_in_time = first is None or yours.first >= first.first
    ends_in_time = last is None or yours.last <= last.last
    is_too_early = first is not None and yours.last < first.first
    is_too_late = last is not None and yours.first > last.last
    state: CheckState = (
        "met"
        if starts_in_time and ends_in_time
        else "unmet"
        if is_too_early or is_too_late
        # Only a part of the student's year is inside.
        else "unclear"
    )
    return _in_text("graduation", state, key, source, first=first, last=last, yours=yours)


# --- Languages and the trip ---


def _languages(
    stated: Requirements, assessment: Assessment, profile: Profile, by_rules: bool
) -> list[Check]:
    named = {one.value.code: one for one in stated.languages}
    checks = []
    for need in assessment.required_languages:
        code = need.code.lower()
        quote = named[code].quote if code in named else ""
        demand = LanguageDemand(code, need.level)
        checks.append(_language(profile, demand, quote))
    known = {need.code.lower() for need in assessment.required_languages}
    for one in stated.languages:
        # The AI is asked for every required language, so what it left out is not required.
        if one.value.code not in known and (by_rules or one.is_optional):
            checks.append(_language(profile, one.value, one.quote, one.is_optional))
    return checks


def _language(
    profile: Profile, demand: LanguageDemand, quote: str, is_optional: bool = False
) -> Check:
    have = profile.languages.get(demand.code)
    if have is None:
        state: CheckState = "unmet"
    elif profile.speaks(demand.code, demand.level or _WORKING_LEVEL):
        state = "met"
    else:
        state = "unmet" if demand.level else "unclear"
    key = ("language_wish" if is_optional else "language_need") + ("" if have else "_missing")
    values: dict[str, object] = {"language": _Language(demand.code, demand.level), "have": have}
    return Check("language", state, key, values, quote, is_optional)


def _commute(profile: Profile, trip: Trip) -> Check:
    if trip.is_remote:
        return Check("commute", "met", "remote")
    minutes = trip.from_home
    if minutes is None:
        return Check("commute", "not_stated", "commute_unknown")
    if not trip.is_exact:
        return Check("commute", "not_stated", "commute_centre", {"minutes": minutes})
    limit = profile.max_commute_minutes
    values: dict[str, object] = {"minutes": minutes, "limit": limit}
    return Check("commute", "unmet" if minutes > limit else "met", "commute_limit", values)
