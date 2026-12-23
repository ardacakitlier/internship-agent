"""Reads the time of an interview from a message such as '14.01 15:30-16:15 Google Meet'.

Dates are written as in Turkey and Poland, with the day first. The bot repeats what it understood
with the weekday and the month in words, so that a mistake is easy to see.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from .agenda import WARSAW
from .text import normalize

_USUAL_LENGTH = timedelta(hours=1)
_LONGEST_PLACE = 300
# A date without a year that is this far away was more likely a slip about the past.
_FURTHEST = timedelta(days=270)

_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "ocak january jan", "subat february feb", "mart march mar", "nisan april apr",
            "mayis may", "haziran june jun", "temmuz july jul", "agustos august aug",
            "eylul september sep", "ekim october oct", "kasim november nov",
            "aralik december dec",
        ),
        start=1,
    )
    for name in names.split()
}  # fmt: skip
_WEEKDAYS = {
    name: number
    for number, names in enumerate(
        (
            "pazartesi monday mon", "sali tuesday tue", "carsamba wednesday wed",
            "persembe thursday thu", "cuma friday fri", "cumartesi saturday sat",
            "pazar sunday sun",
        )
    )
    for name in names.split()
}  # fmt: skip
_NEAR = {"bugun": 0, "today": 0, "yarin": 1, "tomorrow": 1}

_DATE = re.compile(
    r"\s*(?:(?P<iso>\d{4}-\d{1,2}-\d{1,2})"
    r"|(?P<day>\d{1,2})[./](?P<month>\d{1,2})(?:[./](?P<year>\d{4}))?\.?"
    r"|(?P<named_day>\d{1,2})\.?\s+(?P<name>[^\W\d_]+)\.?(?:\s+(?P<named_year>\d{4}))?(?!\S)"
    r"|(?P<word>[^\W\d_]+))"
)
_CLOCK = re.compile(
    r"[\s,]*(?:(?:saat|at|o)\s+)?(?P<hour>\d{1,2})[:.](?P<minute>\d{2})(?!\d)"
    r"(?:\s*[-\u2013]\s*(?P<end_hour>\d{1,2})[:.](?P<end_minute>\d{2})(?!\d))?",
    re.IGNORECASE,
)


class WhenError(Exception):
    def __init__(self, problem: Literal["unclear", "past"]) -> None:
        super().__init__(problem)
        self.problem = problem


@dataclass(frozen=True)
class When:
    start: datetime
    end: datetime
    place: str


def read_when(text: str, now: datetime) -> When:
    now = now.astimezone(WARSAW)
    found = _DATE.match(text)
    clock = _CLOCK.match(text, found.end()) if found else None
    if found is None or clock is None:
        raise WhenError("unclear")
    try:
        day, has_year = _day(found, now.date())
        start = _at(day, clock["hour"], clock["minute"])
        if start <= now and not has_year:
            start = _at(day.replace(year=day.year + 1), clock["hour"], clock["minute"])
            if start - now > _FURTHEST:
                raise WhenError("past")
        end = (start.astimezone(UTC) + _USUAL_LENGTH).astimezone(WARSAW)
        if clock["end_hour"]:
            end = _at(start.date(), clock["end_hour"], clock["end_minute"])
    except ValueError:  # 31.02, 25:00 or an hour that does not exist
        raise WhenError("unclear") from None
    if start <= now:
        raise WhenError("past")
    if end <= start:
        raise WhenError("unclear")
    place = " ".join(text[clock.end() :].strip(" \t\r\n,;-\u2013").split())
    return When(start, end, place[:_LONGEST_PLACE])


def _at(day: date, hour: str, minute: str) -> datetime:
    moment = datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=WARSAW)
    if moment.astimezone(UTC).astimezone(WARSAW).hour != moment.hour:
        raise ValueError("the clock skips this hour in March")
    return moment


def _day(found: re.Match[str], today: date) -> tuple[date, bool]:
    """The day, and whether no other year can be meant."""
    if found["iso"]:
        year, month, day = (int(part) for part in found["iso"].split("-"))
        return date(year, month, day), True
    if found["day"]:
        year = int(found["year"] or today.year)
        return date(year, int(found["month"]), int(found["day"])), bool(found["year"])
    if found["named_day"]:
        name = normalize(found["name"])
        if name not in _MONTHS:
            raise WhenError("unclear")
        year = int(found["named_year"] or today.year)
        return date(year, _MONTHS[name], int(found["named_day"])), bool(found["named_year"])
    word = normalize(found["word"])
    if word in _NEAR:
        return today + timedelta(days=_NEAR[word]), True
    if word in _WEEKDAYS:
        # 'Friday' on a Friday is the one in a week. Today has its own word.
        return today + timedelta(days=(_WEEKDAYS[word] - today.weekday() - 1) % 7 + 1), True
    raise WhenError("unclear")
