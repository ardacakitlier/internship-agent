"""Where the work happens: at home, in the office, or both.

Some sources say it. Otherwise the listing's own words do. Only clear ones count, because clouds,
apps and models are called hybrid too.
"""

import re
from typing import NamedTuple

from .filters import in_warsaw
from .models import Decision, Job, Workplace
from .text import normalize

_HYBRID = re.compile(
    r"\bhybrid[ -](?:work\w*|role|position|schedule|internship|office|setup|arrangement)\b"
    r"|\bwork\w* (?:in )?(?:an? |our )?hybrid\b"
    r"|\b(?:prac\w+|tryb\w*|model\w*|form\w+):? hybrydow\w+"
    r"|\bhybrydow\w+ (?:prac|tryb|model|form)\w*"
    r"|\bhybrydowo\b"
)
# 'Data Intern (hybrid)' and 'Warsaw, Hybrid', but not 'Hybrid Cloud Intern'.
_ON_ITS_OWN = re.compile(r"(?:^|[(\[,|/–-] ?)hybr[iy]d\w*(?= ?(?:[)\],|/–-]|$))")
_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "jeden": 1, "dwa": 2, "trzy": 3, "cztery": 4,
}  # fmt: skip
_COUNT = rf"(?:\d ?(?:-|to|do|or|lub) ?)?(?P<days>[1-4]|{'|'.join(_NUMBERS)}) (?:days?|dni|dzien)\b"
_OFFICE = r"(?:office|on-?site|on site|biur\w+|stacjonarn\w+)\b"
_AT_HOME = r"(?:remote\w*|home|zdaln\w+|dom\w*)\b"
# The words between the two must not name the days at home: '2 days remote, 3 days in the office'.
_BETWEEN = rf"(?:[ ,(-]+(?!{_AT_HOME}|\d)[\w/]+){{0,6}}?[ ,(-]+"
_OFFICE_DAYS = (
    re.compile(rf"\b{_COUNT}{_BETWEEN}{_OFFICE}"),
    re.compile(
        rf"\b{_OFFICE}[:]?{_BETWEEN}{_COUNT}(?!(?: (?:a|per|w) (?:week|tygodniu))? {_AT_HOME})"
    ),
)


_WORDS = re.compile(r"[a-z]+|\d+[a-z]?\b")
_NO_NAMES = {
    "ulica", "aleja", "aleje", "plac", "street", "avenue", "warszawa", "warsaw", "office", "biuro",
    "floor", "pietro", "building", "budynek",
}  # fmt: skip


class WorkPlan(NamedTuple):
    place: Workplace
    # A week, for hybrid work whose listing says so. Of '2-3 days' the higher one.
    office_days: int | None = None


def work_plan(job: Job) -> WorkPlan:
    text = normalize(f"{job.title} {job.location} {job.description}")
    is_here = in_warsaw(job.location)
    place = job.workplace
    if place is None and is_here and _says_hybrid(job, text):
        # Also when it is marked as remote. Search engines do that as soon as they see the word.
        place = "hybrid"
    if place is None or (place == "hybrid" and job.is_remote and not is_here):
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
    """Whether both name the same street and number, whatever else they say."""
    said, listed = (_WORDS.findall(normalize(text)) for text in (place, address))
    street = [word for word in listed if len(word) > 3 and word.isalpha() and word not in _NO_NAMES]
    number = [word for word in listed if word[0].isdigit()]
    return bool(street and number) and street[0] in said and number[0] in said


def _office_days(text: str) -> int | None:
    for pattern in _OFFICE_DAYS:
        if match := pattern.search(text):
            days = match["days"]
            return _NUMBERS.get(days) or int(days)
    return None
