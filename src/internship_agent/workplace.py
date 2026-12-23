"""Where the work happens: at home, in the office, or both.

Some sources say it. Otherwise the listing's own words do. Only clear ones count, because clouds,
apps and models are called hybrid too.
"""

import math
import re
from itertools import pairwise
from typing import NamedTuple

from .filters import in_warsaw
from .models import Decision, Job, Workplace
from .profile import WEEKDAYS
from .text import normalize

_HYBRID = re.compile(
    r"\bhybrid[ -](?:work(?:ing|place)?|role|position|schedule|internship|setup|arrangement"
    r"|office(?! ?365))\b"
    # The word must end the thought: 'work in a hybrid cloud' says nothing about the place.
    r"|\bwork\w* (?:in )?(?:an? |our )?hybrid"
    r"(?: (?:model|mode|way|from|with|and|or)\b| \d| ?[,.;:()!]| [-–]|$)"
    r"|\bhybrid model\b[^.]{0,30}\bdays?\b"
    r"|\b(?:prac\w+|tryb\w*|modelu?|form\w+):? hybrydow\w+"
    r"|\bhybrydow\w+ (?:prac\w*|tryb\w*|form\w*|modelu|model\w* pracy)\b"
    r"|\bhybrydowo\b"
)
# 'Data Intern (hybrid)' and 'Warsaw, Hybrid', but not 'Hybrid Cloud Intern'.
_ON_ITS_OWN = re.compile(r"(?:^|[(\[,|/–-] ?)hybr[iy]d\w*(?= ?(?:[)\],|/–-]|$))")
_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "jeden": 1, "dwa": 2, "trzy": 3, "cztery": 4,
}  # fmt: skip
_STEP = r"(?:/| (?:(?:a|per|each|every|w|na) )?)"
_WEEK = r"(?:week|tydzien|tygodni\w*)"
_MONTH = r"(?:month|miesiac\w*)"
_COUNT = (
    rf"(?:\d ?(?:-|to|do|or|lub) ?)?(?P<days>\d{{1,2}}|{'|'.join(_NUMBERS)}) (?:days?|dni|dzien)\b"
    rf"(?:(?P<monthly>{_STEP}{_MONTH})|{_STEP}{_WEEK})?"
)
_OFFICE = r"(?:office|on-?site|on site|biur\w+|stacjonarn\w+)\b"
_AT_HOME = r"(?:remote\w*|home|zdaln\w+|dom\w*)\b"
# The words between the two must not name the days at home: '2 days remote, 3 days in the office'.
_BETWEEN = rf"(?:[ ,(-]+(?!{_AT_HOME}|\d)[\w/]+){{0,6}}?[ ,(-]+"
_OFFICE_DAYS = (
    re.compile(rf"\b{_COUNT}{_BETWEEN}{_OFFICE}(?P<then_monthly>{_STEP}{_MONTH})?"),
    re.compile(
        rf"\b{_OFFICE}[:]?{_BETWEEN}{_COUNT}(?!(?:{_STEP}(?:{_WEEK}|{_MONTH}))? {_AT_HOME})"
        r"(?P<then_monthly>)"
    ),
)
_WEEKS_IN_A_MONTH = 4

_WORDS = re.compile(r"[a-z]+|\d+[a-z]?\b")
# Words before a number that do not name a street: 'pietro 3', 'Warszawa 00-120'.
_NO_STREETS = {
    "warszawa", "warsaw", "polska", "poland", "office", "biuro", "floor", "level", "pietro",
    "building", "budynek", "room", "pokoj", "sala", "suite", "unit", "lokal", "lok",
}  # fmt: skip


class WorkPlan(NamedTuple):
    place: Workplace
    # A week, for hybrid work whose listing says so. Of '2-3 days' the higher one, and one for
    # 'two days a month'.
    office_days: int | None = None


def work_plan(job: Job) -> WorkPlan:
    text = normalize(f"{job.title} {job.location} {job.description}")
    place = job.workplace
    if place is None and in_warsaw(job.location) and _says_hybrid(job, text):
        # Also when it is marked as remote. Search engines do that as soon as they see the word.
        place = "hybrid"
    if place is None:
        place = "remote" if job.is_remote else "office"
    return WorkPlan(place, _office_days(text) if place == "hybrid" else None)


def _says_hybrid(job: Job, text: str) -> bool:
    title, location = normalize(job.title), normalize(job.location)
    return bool(_HYBRID.search(text) or _ON_ITS_OWN.search(title) or _ON_ITS_OWN.search(location))


def place_of(job: Job, decision: Decision | None) -> Workplace:
    """What the listing was judged as. Decisions of older versions only knew remote work."""
    if decision and decision.workplace:
        return decision.workplace
    return "remote" if job.is_remote else "office"


def is_same_address(place: str, address: str) -> bool:
    """Whether both name the same street with the same number, whatever else they say."""
    listed = _streets(address)
    return bool(listed) and listed[0] in _streets(place)


def _streets(text: str) -> list[tuple[str, str]]:
    """'ul. Emilii Plater 53, room 10' has one: the last word of its name, and the number after."""
    words = _WORDS.findall(normalize(text))
    return [
        (name, number)
        for name, number in pairwise(words)
        if number[0].isdigit() and name.isalpha() and len(name) > 2 and name not in _NO_STREETS
    ]


def _office_days(text: str) -> int | None:
    for pattern in _OFFICE_DAYS:
        for match in pattern.finditer(text):
            days = _NUMBERS.get(match["days"]) or int(match["days"])
            if match["monthly"] or match["then_monthly"]:
                days = math.ceil(days / _WEEKS_IN_A_MONTH)
            if 1 <= days < len(WEEKDAYS):
                return days
    return None
