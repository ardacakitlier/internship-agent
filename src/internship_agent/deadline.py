"""Until when a listing takes applications.

Hiring systems rarely give the date in a field of its own, so it is also read from the text. Only a
whole date next to words about applying counts. Without a year, or with one that could be read two
ways such as 03/04/2027, there is no answer: a wrong date would hide an open internship.
"""

import re
from datetime import date

from .models import Job
from .requirements import MONTH, MONTHS
from .text import normalize

_DATE = (
    rf"(?:(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\.? (?:of )?(?P<month>{MONTH}),? (?P<year>20\d\d)|"
    rf"(?P<us_month>{MONTH}) (?P<us_day>\d{{1,2}})(?:st|nd|rd|th)?,? (?P<us_year>20\d\d)|"
    r"(?P<iso>20\d\d-\d\d-\d\d)|"
    r"(?P<dot_day>\d{1,2})\.(?P<dot_month>\d{1,2})\.(?P<dot_year>20\d\d))\b"
)
_APPLYING = r"(?:applications?|cvs?|resumes?)"
_ZGLOSZENIE = r"(?:cv|aplikacj\w+|zgloszen\w*|dokument\w*)"
_ABOUT_APPLYING = (
    r"(?:application deadline|closing date|^deadline|"
    r"deadline (?:for|to) (?:applications?|apply\w*|submi\w+)|"
    r"(?:applications?|recruitment|vacancy|posting) (?:will )?close[sd]?|recruitment ends|"
    rf"(?:apply|{_APPLYING}|(?:send|submit\w*) (?:\w+ ){{0,3}}{_APPLYING})\b[^.\n;]{{0,60}}?"
    r"\b(?:by|until|till|before|no later than|not later than)|"
    r"termin\w* (?:skladania|nadsylania|przyjmowania|aplikowania|zgloszen|aplikacji|rekrutacji)|"
    r"(?:aplikuj\w*|aplikowac|zglos|zglaszac|zgloszen\w*|rekrutacja (?:trwa|potrwa)|nabor\w*|"
    rf"{_ZGLOSZENIE} (?:\w+ ){{0,3}}(?:przyjm|przes|nades|nadsy|wys|sklad|zloz)\w*|"
    rf"(?:przes|nades|nadsy|wys|sklad|zloz)\w* (?:\w+ ){{0,3}}{_ZGLOSZENIE})"
    r"\b[^.\n;]{0,60}?\bdo(?: dnia| konca dnia)?)"
)
# A few words may stand in between: 'by the end of the day on'.
_UNTIL = re.compile(rf"(?:\b|^){_ABOUT_APPLYING}\b[^.\n;\d]{{0,30}}?{_DATE}")


def closing_day(job: Job) -> date | None:
    if job.closes_at:
        return job.closes_at.date()
    for line in job.description.splitlines():
        for match in _UNTIL.finditer(normalize(line)):
            if day := _to_day(match):
                return day
    return None


def _to_day(match: re.Match[str]) -> date | None:
    try:
        if match["iso"]:
            return date.fromisoformat(match["iso"])
        if match["dot_day"]:
            return date(int(match["dot_year"]), int(match["dot_month"]), int(match["dot_day"]))
        prefix = "us_" if match["us_day"] else ""
        month = MONTHS[match[f"{prefix}month"]]
        return date(int(match[f"{prefix}year"]), month, int(match[f"{prefix}day"]))
    except ValueError:  # the 31st of February
        return None
