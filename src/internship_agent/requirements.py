"""What a listing demands besides skills: time, studies and languages, in English and in Polish.

Fixed rules read it and not the AI, so the AI's stored answers stay valid. Only clear words count.
Whatever is not understood is left out, because a demand that nobody made would rule a listing out.
Whether the student meets the demands is decided in `eligibility.py`.
"""

import re
from collections.abc import Callable, Iterator, Sequence
from functools import lru_cache
from typing import Literal, NamedTuple

from .models import CEFR_ORDER, Cefr, Job
from .skills import wishes
from .text import names_a_wish, normalize

FULL_TIME_HOURS = 40
# The lecture-free time from July to September. Classes already end in the middle of June, so a stay
# of four months overlaps with them only for a few weeks.
BREAK_MONTHS = 3
NEARLY_A_BREAK_MONTHS = 4
_WEEKS_PER_MONTH = 52 / 12
_LONGEST_QUOTE = 200
# Nobody writes a longer sentence. The limit keeps a strange listing from taking minutes.
_LONGEST_SENTENCE = 1000

WorkingTime = Literal["full", "part", "either"]
Season = Literal["summer", "term"]
# 'either': students and graduates. 'degree': a degree is named, but not whether students may apply.
Status = Literal["student", "either", "graduate", "degree"]


class Stated[T](NamedTuple):
    value: T
    quote: str  # the listing's own words
    is_optional: bool = False


class LanguageDemand(NamedTuple):
    code: str
    level: Cefr | None  # None: the language is demanded, but not how well
    is_exact: bool = False  # The listing gives the CEFR level. 'Fluent' only suggests one.


class StudyYears(NamedTuple):
    first: int
    last: int | None = None
    # 'After the 2nd year' suits a student who finishes that year before the internship.
    is_completed: bool = False
    # 'Final year': at least the third, but its number depends on how long the degree takes.
    from_the_end: Literal[1, 2] | None = None


class Dates(NamedTuple):
    """A month, a season or a whole year."""

    year: int
    first_month: int = 1
    last_month: int = 12

    @property
    def first(self) -> tuple[int, int]:
        return self.year, self.first_month

    @property
    def last(self) -> tuple[int, int]:
        return self.year, self.last_month


class DateRange(NamedTuple):
    first: Dates | None
    last: Dates | None


class Requirements(NamedTuple):
    working_time: Stated[WorkingTime] | None = None
    weekly_hours: Stated[int] | None = None  # the least that is accepted
    flexible_hours: Stated[bool] | None = None
    period: Stated[Season] | None = None
    months: Stated[float] | None = None  # the shortest stay that is accepted
    status: Stated[Status] | None = None
    years: Stated[StudyYears] | None = None
    graduation: Stated[DateRange] | None = None
    languages: tuple[Stated[LanguageDemand], ...] = ()

    @property
    def season(self) -> Season | None:
        """Whether it can be done in the summer break. None when the listing leaves that open.

        How long it takes says more than its name: a 'summer internship' of six months is none.
        """
        if self.months and self.months.value > NEARLY_A_BREAK_MONTHS:
            return "term"
        if self.period is None:
            return None
        is_longer = self.months is not None and self.months.value > BREAK_MONTHS
        return None if self.period.value == "summer" and is_longer else self.period.value


class _Line(NamedTuple):
    words: str  # as written
    text: str  # normalized
    is_optional: bool
    is_in_wishes: bool  # under a heading such as 'nice to have'

    @property
    def is_wish(self) -> bool:
        """By its own words. A heading is not trusted for hours, which often stand far below it."""
        return names_a_wish(self.text) is not None

    def says[T](self, value: T, is_optional: bool = False) -> Stated[T]:
        quote = " ".join(self.words.split()).strip("•*-– ")
        if len(quote) > _LONGEST_QUOTE:
            quote = quote[: _LONGEST_QUOTE - 1].rsplit(" ", 1)[0] + "…"
        return Stated(value, quote, is_optional)


def read(job: Job) -> Requirements:
    return _read(job.title, job.description)


@lru_cache(maxsize=5000)  # more than the listings of a month
def _read(title: str, description: str) -> Requirements:
    lines = [_Line(title, normalize(title), False, False)]
    lines += [
        _Line(
            sentence.words,
            normalize(sentence.words[:_LONGEST_SENTENCE]),
            sentence.is_optional,
            sentence.is_in_wishes,
        )
        for sentence in wishes(description)
    ]
    working_time, hours = _working_time(lines)
    return Requirements(
        working_time=working_time,
        weekly_hours=hours,
        flexible_hours=next(
            (line.says(True) for line in lines if _FLEXIBLE.search(line.text)), None
        ),
        period=_period(lines),
        months=_months(lines),
        status=_status(lines),
        years=_first(lines, _years),
        graduation=_first(lines, _graduation),
        languages=_languages(lines),
    )


def _first[T](lines: Sequence[_Line], reader: Callable[[str], T | None]) -> Stated[T] | None:
    """What the first line demands that says something. A wish only counts without any demand."""
    found = [
        line.says(value, line.is_optional)
        for line in lines
        if (value := reader(line.text)) is not None
    ]
    return min(found, key=lambda one: one.is_optional, default=None)


# --- Hours and working time ---

_HOURS = re.compile(
    r"(?P<limit>\b(?:up to|ma(?:x|ks)\w*\.?|do|no more than)\s+)?"
    r"(?:\b(?P<low>\d{2})\s*(?:-|–|to|do)\s*)?"
    r"\b(?P<high>\d{2})\s*(?:h|hours|hrs|godzin\w*|godz)\b[^\n]{0,20}\b(?:week|ty(?:g|dz)\w*)"
)
_POLISH_PART = r"(?:niepeln\w*|czesc\w*)\s+(?:etat\w*|wymiar\w*)"
_PART_OF_FULL_TIME = re.compile(
    r"(?<![\d/])(?:(?P<some>[1-4])\s?/\s?(?P<of>[2-5])|0[.,](?P<share>\d{1,2})|(?P<half>pol))"
    r"\s+(?:etat\w*|fte)\b"
)
# 'Part- or full-time' leaves out a word on one side.
_PART = re.compile(
    rf"\bpart[ -]?time\b|\bpart(?=[ -]*(?:/|or|and)\s*full[ -]?time)|\b{_POLISH_PART}"
)
_FULL = re.compile(
    r"\bfull[ -]?time\b|\bfull(?=[ -]*(?:/|or|and)\s*part[ -]?time)|"
    r"\b(?:peln(?:y|ym|ego)|pelen|cal(?:y|ym|ego))\s+(?:etat\w*|wymiar\w*)"
)
_FULL_TIME_INTERNSHIP = re.compile(r"\bfull[ -]?time,?\s+(?:\w+\s+){0,3}intern\w*")
_FULL_TIME_STUDIES = re.compile(
    r"\bfull[ -]?time\s+(?:\w+\s+){0,2}(?:stud(?!ios?\b)\w*|education|enrol\w*|degree|undergrad\w*|"
    r"universit\w*|college|master\w*|bachelor\w*|phd|mba)|"
    r"\b(?:enrolled|studying|attending)\b[^.,]{0,40}\bfull[ -]?time\b"
)
# Then 'full-time' is about a job later on, or about somebody else.
_ANOTHER_JOB = re.compile(
    r"\b(?:future|after\w*|post-internship|follow\w*|conver\w*|careers?|hir(?:e|ed|ing)|becom\w*|"
    r"prepar\w*|return\w*|employees?|colleagues|lead to|experience|po|pozniej\w*|przyszl\w*|"
    r"doswiadczen\w*|mozliwosc\w* (?:\w+ )?zatrudnieni\w*)\b|"
    r"\bfull[ -]?time (?:\w+ ){0,3}(?:offers?|engineers?|developers?)\b"
)
_FLEXIBLE = re.compile(
    r"\bflexi(?:ble|bility)?[ -]?(?:in )?(?:\w+ ){0,2}(?:hours|time|schedul\w*)\b|"
    r"\belastyczn\w* (?:\w+ )?(?:godzin\w*|grafik\w*|czas\w*|harmonogram\w*)|"
    r"\bcombin\w* (?:\w+ ){1,4}(?:stud(?:y|ies)|universit\w*)\b|"
    r"\b(?:laczeni\w*|polaczyc|laczyc|pogodzi\w*) (?:\w+ ){1,4}(?:stud\w*|nauk\w*|uczelni\w*)"
)


def _working_time(
    lines: Sequence[_Line],
) -> tuple[Stated[WorkingTime] | None, Stated[int] | None]:
    """Full-time or part-time, and the fewest hours a week that are accepted.

    '20-40 hours' suits a student with 20 free hours. 'Up to 40 hours' does not say what the least
    is. '3/4 etatu' is a number of hours too.
    """
    hours: list[Stated[int]] = []
    full: Stated[WorkingTime] | None = None
    part: Stated[WorkingTime] | None = None
    for line in lines:
        text = line.text
        if line.is_wish:
            continue
        hours += [
            line.says(int(match["low"] or match["high"]))
            for match in _HOURS.finditer(text)
            if match["low"] or not match["limit"]
        ]
        hours += [line.says(share) for share in _shares_of_full_time(text)]
        is_about_it = not (_ANOTHER_JOB.search(text) or _FULL_TIME_STUDIES.search(text))
        if _FULL_TIME_INTERNSHIP.search(text) or (is_about_it and _FULL.search(text)):
            full = full or line.says("full")
        if is_about_it and _PART.search(text):
            part = part or line.says("part")
    working_time = part._replace(value="either") if full and part else full or part
    return working_time, min(hours, key=lambda one: one.value, default=None)


def _shares_of_full_time(text: str) -> Iterator[int]:
    for match in _PART_OF_FULL_TIME.finditer(text):
        if match["half"]:
            share = 0.5
        elif match["share"]:
            share = float(f"0.{match['share']}")
        else:
            share = int(match["some"]) / int(match["of"])
        if 0 < share < 1:
            yield round(share * FULL_TIME_HOURS)


# --- When, and for how long ---

_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "twelve": 12, "dwa": 2,
    "dwoch": 2, "trzy": 3, "trzech": 3, "cztery": 4, "czterech": 4, "piec": 5, "pieciu": 5,
    "szesc": 6, "szesciu": 6,
}  # fmt: skip
_NUMBER = rf"(?:\d{{1,2}}|{'|'.join(_NUMBERS)})"
_LENGTH = re.compile(
    r"(?P<limit>\b(?:up to|ma(?:x|ks)\w*\.?|do|no more than|recommended|ideally|zalecan\w*)\s+)?"
    rf"(?<![\w.,/])(?P<low>{_NUMBER})\+?(?:\s?(?:-|–|to|do)\s?{_NUMBER})?(?:\+| or more)?"
    r"[\s-]{0,2}"
    r"(?P<unit>months?|miesi\w+|weeks?|tygodni\w*)\b"
    r"(?P<wish>\W{0,2}(?:recommended|preferred|zalecan\w*)(?! \d))?"
)
_IT_LASTS = re.compile(
    r"\b(?:duration|period|length|last(?:s|ing)?|long|intern\w*|program\w*|placement|contract|"
    r"umow\w*|staz\w*|praktyk\w*|trwa\w*|okres\w*|commit\w*|availab\w*|dostepn\w*|minimum|min|"
    r"at least|co najmniej|przynajmniej)\b"
)
_NOT_ITS_LENGTH = re.compile(
    r"\b(?:experience|doswiadczen\w*|notice|wypowiedzeni\w*|probation\w*|probn\w*|holidays?|"
    r"vacation|urlop\w*|leave|every|co|ago|after|po|first|last|within|w ciagu|old|salary|break|"
    r"przerw\w*)\s+(?:\w+\s+){0,2}$"
)
MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "january jan styczen stycznia styczniu ocak", "february feb luty lutego lutym subat",
            "march mar marzec marca marcu mart", "april apr kwiecien kwietnia kwietniu nisan",
            "may maj maja maju mayis", "june jun czerwiec czerwca czerwcu haziran",
            "july jul lipiec lipca lipcu temmuz", "august aug sierpien sierpnia sierpniu agustos",
            "september sept sep wrzesien wrzesnia wrzesniu eylul",
            "october oct pazdziernik pazdziernika pazdzierniku ekim",
            "november nov listopad listopada listopadzie kasim",
            "december dec grudzien grudnia grudniu aralik",
        ),
        1,
    )
    for name in names.split()
}  # fmt: skip
MONTH = rf"(?:{'|'.join(sorted(MONTHS, key=len, reverse=True))})"
_FROM_MONTH_TO_MONTH = re.compile(
    rf"\b(?P<from>{MONTH})\.?(?: 20\d\d)?\s?(?:-|–|—|to|until|till|through|do)\s?"
    rf"(?:the )?(?:(?:end|beginning|middle) of |konca |polowy |\d{{1,2}}\.? )?(?P<to>{MONTH})\b"
)
_SUMMER = (
    r"(?:summer|lato|latem|letni\w*|wakacj\w*|wakacyjn\w*)"
    r"(?! (?:part(?:y|ies)|events?|picnics?|camps?|fridays?|festivals?|outings?|imprez\w*)\b)"
)
_IN_THE_SUMMER = re.compile(
    rf"\b{_SUMMER}(?: of)? 20\d\d\b|"
    rf"\b{_SUMMER} (?:\w+ ){{0,3}}(?:intern\w*|placement|program\w*|job|break|holidays?|vacation|"
    rf"staz\w*|praktyk\w*|okres\w*|przerw\w*)|"
    rf"\b(?:intern\w*|placement|staz\w*|praktyk\w*|period|season|okres\w*|termin\w*|start\w*)\b"
    rf"[^.]{{0,30}}\b{_SUMMER}\b"
)
_NOT_THIS_SUMMER = re.compile(r"\b(?:experience|previous|past|doswiadczen\w*|poprzedni\w*)\b")
_IN_THE_TERM = re.compile(
    r"\b(?:during|throughout|in) the (?:academic|school|university) year\b|"
    r"\bw (?:trakcie|ciagu|czasie) roku (?:akademicki|szkoln)\w*|\bsemest\w* (?:letni|zimow)\w*|"
    r"\b(?:fall|autumn|spring|winter)(?: 20\d\d)? (?:\w+ )?(?:intern\w*|placement|term|semester)\b"
)
_APPLYING = re.compile(r"\b(?:appl(?:y|ications?)|deadline|rekrutacj\w*|aplik\w*|zgloszeni\w*)\b")


def _months(lines: Sequence[_Line]) -> Stated[float] | None:
    """Of 'minimum 4 months, 6 months recommended' only the minimum is a demand."""
    found: list[Stated[float]] = []
    for line in lines:
        if not _IT_LASTS.search(line.text):
            continue
        for match in _LENGTH.finditer(line.text):
            before = line.text[: match.start()]
            is_wish = match["wish"] or (line.is_wish and not _AT_LEAST.search(before))
            is_about_it = not (
                _NOT_ITS_LENGTH.search(before) or _WORK_EXPERIENCE.search(line.text[match.end() :])
            )
            if match["limit"] or is_wish or not is_about_it:
                continue
            count = _NUMBERS.get(match["low"]) or int(match["low"])
            is_weeks = match["unit"].startswith(("week", "tyg"))
            found.append(line.says(count / _WEEKS_PER_MONTH if is_weeks else float(count)))
    return min(found, key=lambda one: one.value, default=None)


def _period(lines: Sequence[_Line]) -> Stated[Season] | None:
    """Words about the academic year win: 'also during the academic year' names both."""
    summer: Stated[Season] | None = None
    for line in lines:
        text = line.text
        if _IN_THE_TERM.search(text):
            return line.says("term")
        if _GRADUATION.search(text) or _APPLYING.search(text):
            continue
        if months := _FROM_MONTH_TO_MONTH.search(text):
            first, last = MONTHS[months["from"]], MONTHS[months["to"]]
            if not 6 <= first <= last <= 9:
                return line.says("term")
            summer = summer or line.says("summer")
        elif _IN_THE_SUMMER.search(text) and not _NOT_THIS_SUMMER.search(text):
            summer = summer or line.says("summer")
    return summer


# --- Studies ---

_STUDENTS = re.compile(
    r"\bstuden\w+|\bstudiuj\w*|\b(?:trakcie|podczas) studiow\b|\benrol\w*|"
    r"\bpursu\w+|\bstudying\b|\bundergraduates?\b|\bworking towards?\b|\bkontynuuj\w* nauk\w*"
)
_GRADUATES = re.compile(
    r"\bgraduates\b|\brecent(?:ly)? gradua\w+|\babsolwen\w+|"
    r"\b(?:recently|or) completed\b|\bcompleted (?:(?!years?|semest)\w+['’]?s? ){0,4}degree\b"
)
_HAS_GRADUATED = re.compile(
    r"\bmust have (?:already )?graduated\b|\b(?:recent )?graduates only\b|"
    r"\bonly (?:recent )?graduates\b|"
    r"\b(?:ha(?:ve|s)|holds?|with) (?:an? )?(?:completed|finished) (?:\w+['’]?s? ){0,3}degree\b|"
    r"\bcompleted (?:(?!years?|semest)\w+['’]?s? ){0,3}degree (?:is )?required\b|"
    r"\bukonczon\w* studi\w*|\bwyksztalceni\w* wyzsz\w*|\bjestes absolwen\w*"
)
_DEGREE = re.compile(
    r"\b(?:bachelor|master)(?:['’]?s)?(?: or (?:bachelor|master)(?:['’]?s)?)? degree\b|"
    r"\b(?:university|college|bsc|msc) degree\b"
)


def _status(lines: Sequence[_Line]) -> Stated[Status] | None:
    """Whether it is for students. Somewhere a listing for students says so, so that counts more
    than a line about a completed degree."""
    firm = [line for line in lines if not line.is_optional]
    # Also as a wish: 'students are welcome'.
    students = next((line for line in lines if _STUDENTS.search(line.text)), None)
    if students:
        accepted = next((line for line in firm if _GRADUATES.search(line.text)), None)
        return accepted.says("either") if accepted else students.says("student")
    if line := next((line for line in firm if _HAS_GRADUATED.search(line.text)), None):
        return line.says("graduate")
    for line in firm:
        if _DEGREE.search(line.text) or _GRADUATES.search(line.text):
            return line.says("degree")
    return None


_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "ii": 2, "iii": 3, "iv": 4, "v": 5,
}  # fmt: skip
_POLISH_ORDINALS = {"pierwsz": 1, "drug": 2, "trzeci": 3, "czwart": 4, "piat": 5}
_AND = r"(?:\s?(?:-|–|,|/|&|\bto\b|\bor\b|\band\b|\bdo\b|\blub\b|\boraz\b|\balbo\b|\bi\b)\s?)+"
_NTH = r"(?:[1-6](?:st|nd|rd|th)|first|second|third|fourth|fifth)"
_POLISH_NTH = r"(?:[1-6]\.?|iii|ii|iv|v|(?:pierwsz|drug|trzeci|czwart|piat)\w*)"
_STUDY_YEAR = re.compile(
    rf"\b(?P<nth>(?:[1-6]{_AND})*{_NTH}(?:{_AND}{_NTH})*)[ -]years?\b|"
    rf"\byears? (?P<number>[1-6](?:{_AND}[1-6])*)\b(?! years?\b)|"
    rf"(?<![\w.,/-])(?P<polish>{_POLISH_NTH}(?:{_AND}{_POLISH_NTH})*)\s?rok(?:u|iem|ow)?\b"
)
_COMPLETED_YEARS = re.compile(
    rf"\b(?:complet\w+|finish\w+) (?:at least |a minimum of |minimum )?(?P<count>{_NUMBER}) "
    r"(?:full |academic )?years? (?:of|at|in)\b"
)
# 'Last year' alone is about the past.
_LAST_YEARS = re.compile(
    r"\b(?P<penultimate>penultimate|second[- ]to[- ]last|przedostatni\w*)\b|\bfinal[ -]year\b|"
    r"\blast year of (?:your |their |the )?(?:stud|universit|college|degree|bachelor|master)|"
    r"\bstuden\w+ ostatni\w* rok\w*|\bostatni\w* rok\w* (?:studi\w*|nauki)"
)
_STUDIES = re.compile(
    r"\bstud(?!ios?\b)\w*|\buniversit\w*|\bcollege\b|\bdegree\b|\bbachelor\w*|\bmaster\w*|\bundergrad\w*|"
    r"\benrol\w*|\bnauki\b"
)
_AT_LEAST = re.compile(
    r"\b(?:at least|minimum|min\.?|from|od|co najmniej|przynajmniej|powyzej|starting)"
    r"(?: (?:the|in|in the|in your|your|a|z|na))?\s*$"
)
_COMPLETED = re.compile(
    r"\b(?:complet\w+|finish\w+|after|ukoncz\w+|zaliczon\w*|po)"
    r"(?: (?:the|your|at least|min\.?|minimum|co najmniej|przynajmniej))*\s*$"
)
_OR_LATER = re.compile(
    r"^(?: of (?:your |their )?(?:\w+ ){0,2}(?:studies|study|degree|university|college))?"
    r"(?: studiow)?(?: students?)?,?(?: ?\+|\s(?:or|and|lub|i|oraz|albo) (?:above|higher|later|"
    r"more|up|beyond|wyz\w*|starsz\w*|pozniej\w*)|\s?wzwyz| onwards?)"
)
_WORK_EXPERIENCE = re.compile(r"^ (?:of )?(?:\w+ )?(?:experience|doswiadcz\w*|pracy)\b")
SHORTEST_DEGREE_YEARS = 3


def _years(text: str) -> StudyYears | None:
    if not _STUDIES.search(text):
        return None
    if match := _COMPLETED_YEARS.search(text):
        count = _NUMBERS.get(match["count"]) or int(match["count"])
        return StudyYears(count + 1, is_completed=True) if count < 6 else None
    if match := _STUDY_YEAR.search(text):
        before, after = text[: match.start()], text[match.end() :]
        numbers = _ordinals(match["nth"] or match["number"] or match["polish"])
        if not numbers or _WORK_EXPERIENCE.search(after):
            return None
        if _COMPLETED.search(before):
            return StudyYears(min(numbers) + 1, is_completed=True)
        is_from = len(numbers) == 1 and _AT_LEAST.search(before)  # and not 'from 2nd to 4th year'
        is_open = is_from or _OR_LATER.search(after)
        return StudyYears(min(numbers), None if is_open else max(numbers))
    if last := list(_LAST_YEARS.finditer(text)):
        nth: Literal[1, 2] = 2 if any(match["penultimate"] for match in last) else 1
        return StudyYears(SHORTEST_DEGREE_YEARS - nth + 1, from_the_end=nth)
    return None


def _ordinals(text: str) -> list[int]:
    numbers = []
    for word in re.findall(r"\d|[a-z]+", text):
        if word.isdigit():
            numbers.append(int(word))
        elif word in _ORDINALS:
            numbers.append(_ORDINALS[word])
        else:
            numbers += [n for stem, n in _POLISH_ORDINALS.items() if word.startswith(stem)]
    return numbers


_GRADUATION = re.compile(
    r"\bgraduation\b|\bgraduating\b|\b(?:will|to|must|can|who) graduate\b|"
    r"\bgraduate (?:in|by|between)\b|\bclass of\b|\bukonczeni\w* (?:studiow|nauki)\b|"
    r"\bkoncz\w* studia\b|\b(?:data|rok\w*) ukonczenia\b|"
    r"\bcomplet\w* (?:your |their |the |a )?(?:\w+ )?(?:degree|studies)\b|"
    r"\bdegree (?:completion|conferral)\b"
)
# 'Winter 2027' can be the beginning of that year or its end.
_SEASONS = {
    "spring": (3, 6), "summer": (6, 9), "fall": (9, 12), "autumn": (9, 12), "winter": (1, 12),
}  # fmt: skip
_DATE = re.compile(
    rf"\b(?P<month>{MONTH})\.?,? (?P<year_of_month>20\d\d)\b|"
    r"\b(?P<season>spring|summer|fall|autumn|winter)(?: of)? (?P<year_of_season>20\d\d)\b|"
    r"(?<!\d)(?P<number>0?[1-9]|1[0-2])[./](?P<year_of_number>20\d\d)\b|"
    r"\b(?P<iso>20\d\d)-(?P<iso_month>0[1-9]|1[0-2])\b|"
    r"(?<![\d.,])(?P<year>20\d\d)\b"
)
_NOT_AFTER = re.compile(
    r"\b(?:by|before|no later than|not later than|until|latest|up to|do|najpozniej|przed)"
    r"(?: (?:the|end of|the end of|in|w|konca|konca roku|early|late))*\s*$"
)
_NOT_BEFORE = re.compile(
    r"\b(?:after|from|since|no earlier than|not earlier than|earliest|at least|po|od|"
    r"nie wczesniej niz)(?: (?:the|in|w|end of|early|late))*\s*$"
)
_OR_AFTER = re.compile(r"^,? (?:or|and|lub|i) (?:later|after|beyond|pozniej\w*)\b|^ onwards?\b")
_OR_BEFORE = re.compile(r"^,? (?:or|and|lub|i) (?:earlier|before|wczesniej\w*)\b")


def dates_in(text: str) -> list[Dates]:
    return [_to_dates(match) for match in _DATE.finditer(normalize(text))]


def _to_dates(match: re.Match[str]) -> Dates:
    if match["month"]:
        month = MONTHS[match["month"]]
        return Dates(int(match["year_of_month"]), month, month)
    if match["season"]:
        return Dates(int(match["year_of_season"]), *_SEASONS[match["season"]])
    if month_number := match["number"] or match["iso_month"]:
        month = int(month_number)
        return Dates(int(match["year_of_number"] or match["iso"]), month, month)
    return Dates(int(match["year"]))


def _graduation(text: str) -> DateRange | None:
    """'Between December 2027 and July 2028', 'in 2028 or later', 'by June 2028'."""
    word = _GRADUATION.search(text)
    if word is None:
        return None
    # Dates after the word belong to it. Those before it may be about the internship.
    matches = list(_DATE.finditer(text, word.end())) or list(_DATE.finditer(text))
    if not matches:
        return None
    dates = [_to_dates(match) for match in matches]
    first, last = min(dates, key=lambda one: one.first), max(dates, key=lambda one: one.last)
    before, after = text[: matches[0].start()], text[matches[-1].end() :]
    if _OR_AFTER.search(after):
        return DateRange(first, None)
    if _OR_BEFORE.search(after):
        return DateRange(None, last)
    if len(matches) == 1 and _NOT_AFTER.search(before):
        return DateRange(None, last)
    if len(matches) == 1 and _NOT_BEFORE.search(before):
        return DateRange(first, None)
    return DateRange(first, last)


# --- Languages ---

_LANGUAGES = {
    "en": r"english|angielsk\w*",
    "pl": r"polish|polski(?:ego|m|emu)?|po polsku",
    "de": r"german|niemieck\w*",
    "fr": r"french|francusk\w*",
    "es": r"spanish|hiszpansk\w*",
    "it": r"italian|wlosk\w*",
    "uk": r"ukrainian|ukrainsk\w*",
    "ru": r"russian|rosyjsk\w*",
    "cs": r"czech|czesk\w*",
    "nl": r"dutch|niderlandzk\w*|holendersk\w*",
}
_LEVEL_WORDS: dict[Cefr, str] = {
    "C2": r"native|mother tongue|ojczyst\w*",
    "B2": r"fluent(?:ly)?|fluency|proficien\w+|excellent|very good|advanced|good|strong|"
    r"confident(?:ly)?|"
    r"upper[- ]intermediate|biegl\w*|plynn\w*|swobodn\w*|sprawn\w*|zaawansowan\w*|"
    r"(?:bardzo )?dobr\w*",
    "B1": r"communicative|conversational|(?<!upper[- ])intermediate|komunikatywn\w*|"
    r"sredniozaawansowan\w*",
    "A2": r"basics?|elementary|podstaw\w*",
}
_LEVEL = rf"[abc][12]\b\+?|(?:{'|'.join(_LEVEL_WORDS.values())})\b"
_ALTERNATIVE = r"\s?(?:/|-|–|\bor\b|\blub\b)\s?"
_TOKEN = re.compile(
    rf"\b(?P<level>(?:{_LEVEL})(?:{_ALTERNATIVE}(?:{_LEVEL}))*)|"
    + "|".join(rf"\b(?P<{code}>{words})\b" for code, words in _LANGUAGES.items())
)
# 'The Polish market' and 'German customers' are not about speaking it.
_NOT_THE_LANGUAGE = re.compile(
    r"^ (?:market\w*|compan\w+|laws?|customers?|clients?|team|offices?|branch\w*|government|"
    r"startup\w*|"
    r"banks?|tax\w*|accounting|labou?r|entit\w+|citizen\w*|regulations?|economy|business\w*|brands?|"
    r"rynk\w*|firm\w*|spol\w*|praw\w*|klien\w*|bank\w*|oddzial\w*|zespol\w*|obywatel\w*)"
)
# Only these may stand between a language and its level. 'Fluent English and basic Polish' is no
# demand for fluent Polish.
_FILLER = (
    r"[\s.:()&+–—/-]|\b(?:in|of|both|the|a|is|your|written|spoken|verbal|oral|communicat\w*|command|"
    r"knowledge|languages?|level|skills?|minimum|min|at|least|working|user|speakers?|speaking|speak|"
    r"effectively|very|well|on|w|na|po|z|jezyk\w*|j|znajomosc\w*|znasz|poziom\w*|stopni\w*|"
    r"komunik\w*|poslug\w*|mowi\w*|wlada\w*|sie|mowie|slowie|pismie|co|najmniej|przynajmniej)\b"
)
_BESIDE = re.compile(rf"(?:{_FILLER})*")
# The same between several languages that share one level.
_SHARED = re.compile(rf"(?:{_FILLER}|,|\b(?:and|i|oraz)\b)*")
_EITHER = re.compile(r"/|\b(?:or|lub|albo)\b")
_SPEAKING = re.compile(
    r"\b(?:knowledge|command|speak\w*|communicat\w*|znajomosc\w*|znasz|poslug\w*|wlada\w*|mowi\w*|"
    r"komunik\w*|porozumiewa\w*)\b"
)
_IS_DEMANDED = re.compile(
    r"^[ -]speak(?:ing|ers?)\b|"
    r"^(?: language)?(?: skills)?(?: is| are)? (?:required|mandatory|necessary|"
    r"a must|needed|obligatory|wymagan\w*|konieczn\w*|niezbedn\w*)"
)
_LIST_OF_LANGUAGES = re.compile(r"^\W*(?:required )?(?:languages?|jezyki?(?: obce)?)\s?:")
# Offers of the company, and languages that are explicitly not needed.
_NO_DEMAND = re.compile(
    r"\b(?:mozliwosc\w*|okazj\w*|opportunit\w*|lessons?|classes|courses?|lekcj\w*|kurs\w*|"
    r"nauk[ie] jezyk\w*|dofinansowani\w*|cv|resumes?|no polish|without polish|"
    r"not (?:required|necessary|needed|mandatory)|nie wymaga\w*|"
    r"nie (?:jest|sa) (?:wymagan|konieczn)\w*)\b"
)


def _languages(lines: Sequence[_Line]) -> tuple[Stated[LanguageDemand], ...]:
    """Each language once: a demand rather than a wish, a CEFR level rather than words, and then
    the lowest level that is named."""
    found: dict[str, Stated[LanguageDemand]] = {}

    def weight(one: Stated[LanguageDemand]) -> tuple[bool, bool, bool, int]:
        level = one.value.level
        rank = CEFR_ORDER.index(level) if level else 0
        return one.is_optional, level is None, not one.value.is_exact, rank

    for line in lines:
        for one in _languages_in(line):
            code = one.value.code
            if code not in found or weight(one) < weight(found[code]):
                found[code] = one
    return tuple(sorted(found.values(), key=lambda one: one.is_optional))


def _languages_in(line: _Line) -> Iterator[Stated[LanguageDemand]]:
    text = line.text
    if _NO_DEMAND.search(text):
        return
    tokens = list(_TOKEN.finditer(text))
    is_list = bool(_LIST_OF_LANGUAGES.search(text))
    for index, token in enumerate(tokens):
        code = token.lastgroup
        if not code or code == "level" or _NOT_THE_LANGUAGE.search(text[token.end() :]):
            continue
        if _is_one_of_several(text, tokens, index):
            continue
        level = _level_of(text, tokens, index)
        is_optional = line.is_in_wishes or _is_wish(text, token)
        if level or is_list or is_optional or _is_demanded(text, tokens, index):
            demand = LanguageDemand(code, *(level or (None, False)))
            yield line.says(demand, is_optional)


def _is_one_of_several(text: str, tokens: Sequence[re.Match[str]], index: int) -> bool:
    """'Fluent in English or Polish' does not demand either of them."""
    pairs = ((index - 1, index), (index, index + 1))
    return any(
        first >= 0
        and second < len(tokens)
        and "level" not in {tokens[first].lastgroup, tokens[second].lastgroup}
        and _EITHER.search(text[tokens[first].end() : tokens[second].start()])
        for first, second in pairs
    )


def _is_wish(text: str, token: re.Match[str]) -> bool:
    """'Fluent English (German is a plus)' wishes for German, and 'nice to have: German, French' for
    both. A wish covers its own part of the sentence, and all that follows it."""
    wish = names_a_wish(text)
    if wish is None:
        return False
    end = re.search(r"[(),]", text[token.end() :])
    return wish.start() < token.end() + (end.start() if end else len(text))


def _is_demanded(text: str, tokens: Sequence[re.Match[str]], index: int) -> bool:
    """Without a level. 'Knowledge of English and Polish' demands both."""
    if _IS_DEMANDED.search(text[tokens[index].end() :]):
        return True
    start = tokens[index].start()
    return any(
        _SHARED.fullmatch(_TOKEN.sub(" ", text[word.end() : start]))
        for word in _SPEAKING.finditer(text, 0, start)
    )


def _level_of(text: str, tokens: Sequence[re.Match[str]], index: int) -> tuple[Cefr, bool] | None:
    """The level right beside the language, or else the one that it shares with its neighbours."""
    before, after = index - 1, index + 1
    beside: list[tuple[int, bool, str]] = []
    if before >= 0 and tokens[before].lastgroup == "level":
        gap = text[tokens[before].end() : tokens[index].start()]
        if _BESIDE.fullmatch(gap):
            beside.append((len(gap), True, tokens[before].group()))
    if after < len(tokens) and tokens[after].lastgroup == "level":
        gap = text[tokens[index].end() : tokens[after].start()]
        if _BESIDE.fullmatch(gap):
            # 'English - B2, Polish - B1' and 'English B2 Polish B1': a level follows its language.
            beside.append((len(gap), False, tokens[after].group()))
    if beside:
        return _to_level(min(beside)[2])
    shared = [_shared_level(text, tokens, index, step) for step in (-1, 1)]
    known = [level for level in shared if level]
    return min(known, key=lambda one: CEFR_ORDER.index(one[0]), default=None)


def _shared_level(
    text: str, tokens: Sequence[re.Match[str]], index: int, step: Literal[-1, 1]
) -> tuple[Cefr, bool] | None:
    here = index
    while 0 <= here + step < len(tokens):
        first, second = sorted((here, here + step))
        gap = text[tokens[first].end() : tokens[second].start()]
        is_level = tokens[here + step].lastgroup == "level"
        # In 'English (German is a plus)', the bracket is about something else.
        if not _SHARED.fullmatch(gap) or ("(" in gap and not is_level):
            return None
        here += step
        if tokens[here].lastgroup == "level":
            return _to_level(tokens[here].group())
    return None


def _to_level(words: str) -> tuple[Cefr, bool]:
    """Of 'B2/C1' and 'fluent or native', the lower one. A CEFR code is exact, words are not."""
    codes = [level for level in CEFR_ORDER if re.search(rf"\b{level.lower()}\b", words)]
    if codes:
        return codes[0], True
    by_words: Iterator[Cefr] = (
        level
        for level, pattern in reversed(_LEVEL_WORDS.items())
        if re.search(rf"\b(?:{pattern})(?!\w)", words)
    )
    return next(by_words, "B2"), False


_ANY_YEAR = re.compile(
    r"\b(?:any|every|all) years? of (?:your |their )?(?:stud\w+|universit\w+|college|degree)|"
    r"\bstudents? (?:of|from|in) (?:any|every|all) years?\b|"
    r"\b(?:regardless|irrespective) of (?:the |your |their )?year\b|"
    r"\b(?:kazd\w+|dowoln\w+|wszystki\w+) (?:rok\w*|lat\w*) (?:studiow|nauki)|"
    r"\bniezaleznie od roku\b"
)
_NO_EXPERIENCE = re.compile(
    r"\bno (?:(?:prior|previous|work|professional|commercial|relevant) )*experience (?:is |are )?"
    r"(?:required|needed|necessary|expected)|"
    r"\b(?:prior |previous |work |professional )*experience is not (?:required|needed|necessary)|"
    r"\bdoswiadczenie (?:\w+ )?nie jest (?:wymagane|konieczne|potrzebne)|"
    r"\bnie wymagamy (?:\w+ ){0,2}doswiadczenia|\bbez (?:wymaganego )?doswiadczenia\b"
)


def welcome_for_beginners(job: Job) -> Literal["first_year", "no_experience"] | None:
    """Whether the listing itself says that it is open to somebody at the start of their studies.

    It says nothing about listings that leave this open, and it changes no score.
    """
    years = read(job).years
    if years and not years.is_optional and years.value.first == 1:
        return "first_year"
    text = normalize(f"{job.title}\n{job.description}")
    if _ANY_YEAR.search(text):
        return "first_year"
    return "no_experience" if _NO_EXPERIENCE.search(text) else None
