"""Calendar files (.ics): reads a timetable or a calendar, and writes interviews for another one.

USOS, Google, Outlook and Apple all export this format. A calendar file is text from elsewhere, so
its size and the number of its events are limited.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

import httpx
import icalendar
import recurring_ical_events

from .agenda import REMINDERS, WARSAW, CalendarEvent, Interview, midnight

_PAST, _FUTURE = timedelta(days=30), timedelta(days=365)
_MOST_BYTES = 5_000_000
_MOST_EVENTS = 5_000
_LONGEST_TITLE, _LONGEST_PLACE = 200, 300
_MOST_SERIES = 1_000
# An invitation from a stranger can be in the calendar too, and must not keep the program busy.
_FREQUENCIES = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
_WITHIN_A_DAY = ("BYHOUR", "BYMINUTE", "BYSECOND")

CalendarProblem = Literal["address", "connection", "file", "size"]
_MEANING: dict[CalendarProblem, str] = {
    "address": "the calendar address must begin with https://",
    "connection": "the calendar could not be downloaded",
    "file": "this is not a calendar file (.ics)",
    "size": "the calendar is too large",
}


class CalendarError(Exception):
    """A calendar could not be read.

    It never names the address, because whoever knows the address can read the calendar.
    """

    def __init__(self, problem: CalendarProblem) -> None:
        super().__init__(_MEANING[problem])
        self.problem = problem


def download(client: httpx.Client, address: str) -> bytes:
    """A calendar from its secret address, such as the one in the settings of Google Calendar."""
    if address.startswith("webcal://"):
        address = f"https://{address.removeprefix('webcal://')}"
    if not address.startswith("https://"):
        raise CalendarError("address")
    content = bytearray()
    try:
        with client.stream("GET", address) as response:
            response.raise_for_status()
            if response.url.scheme != "https":
                raise CalendarError("address")
            for part in response.iter_bytes():
                content += part
                if len(content) > _MOST_BYTES:
                    raise CalendarError("size")
    except (httpx.HTTPError, httpx.InvalidURL):
        raise CalendarError("connection") from None  # httpx names the address
    return bytes(content)


def read_calendar(content: bytes, now: datetime) -> list[CalendarEvent]:
    """What takes place from a month ago until a year from now, with every repetition."""
    if len(content) > _MOST_BYTES:
        raise CalendarError("size")
    try:
        calendars = icalendar.Calendar.from_ical(content, multiple=True)
    except Exception:  # the library has many kinds of errors for what people write into files
        raise CalendarError("file") from None
    if not calendars or any(calendar.name != "VCALENDAR" for calendar in calendars):
        raise CalendarError("file")
    found = []
    for calendar in calendars:
        # One event with a mistake must not hide all the others.
        calendar.subcomponents = [part for part in calendar.subcomponents if _is_usable(part)]
        if sum("RRULE" in part for part in calendar.subcomponents) > _MOST_SERIES:
            raise CalendarError("size")
        query = recurring_ical_events.of(calendar, components=["VEVENT"], skip_bad_series=True)
        try:
            parts = query.between(now - _PAST, now + _FUTURE)
        except Exception:
            raise CalendarError("file") from None
        found += [_event(part) for part in parts if not _says(part, "STATUS", "CANCELLED")]
    if len(found) > _MOST_EVENTS:
        raise CalendarError("size")
    return sorted(found, key=lambda event: (event.start, event.end, event.title))


def _event(part: icalendar.Event) -> CalendarEvent:
    start, end = _moment(part.start), _moment(part.end)
    is_all_day = not isinstance(part.start, datetime)
    return CalendarEvent(
        title=_line(part.get("SUMMARY"), _LONGEST_TITLE) or "—",
        start=start,
        end=max(start, end),
        place=_line(part.get("LOCATION"), _LONGEST_PLACE),
        is_all_day=is_all_day,
        is_busy=not is_all_day and not _says(part, "TRANSP", "TRANSPARENT"),
    )


def _is_usable(part: icalendar.Component) -> bool:
    if not isinstance(part, icalendar.Event):
        return part.name == "VTIMEZONE"
    try:
        _moment(part.start), _moment(part.end)
        rules = part.get("RRULE") or []
        return all(_is_harmless(rule) for rule in (rules if isinstance(rules, list) else [rules]))
    except Exception:
        return False


def _is_harmless(rule: Any) -> bool:
    """Not every minute, and not again and again on the same day."""
    (frequency,) = rule["FREQ"]
    return (
        str(frequency).upper() in _FREQUENCIES
        and int(rule.get("INTERVAL", [1])[0]) >= 1
        and all(len(rule.get(name, [])) <= 1 for name in _WITHIN_A_DAY)
    )


def _says(part: icalendar.Event, name: str, value: str) -> bool:
    return str(part.get(name, "")).upper() == value


def _moment(value: date) -> datetime:
    """A day begins at midnight in Warsaw, and a time without a time zone is one in Warsaw."""
    if not isinstance(value, datetime):
        return midnight(value).astimezone(UTC)
    return (value if value.tzinfo else value.replace(tzinfo=WARSAW)).astimezone(UTC)


def _line(value: Any, longest: int) -> str:
    return " ".join(str(value or "").split())[:longest]


def write_calendar(interviews: Iterable[Interview], now: datetime, name: str) -> bytes:
    """Interviews as a file that every calendar can import. The id keeps them from doubling."""
    calendar = icalendar.Calendar()
    calendar.add("PRODID", "-//internship-agent//InternOS//EN")
    calendar.add("VERSION", "2.0")
    calendar.add("X-WR-CALNAME", name)
    for interview in interviews:
        event = icalendar.Event()
        event.add("UID", f"interview-{interview.id}@internship-agent")
        event.add("DTSTAMP", now.astimezone(UTC))
        event.add("DTSTART", interview.start.astimezone(UTC))
        event.add("DTEND", interview.end.astimezone(UTC))
        event.add("SUMMARY", summary(interview))
        if interview.place:
            event.add("LOCATION", interview.place)
        for hours in REMINDERS:
            alarm = icalendar.Alarm()
            alarm.add("ACTION", "DISPLAY")
            alarm.add("DESCRIPTION", summary(interview))
            alarm.add("TRIGGER", -timedelta(hours=hours))
            event.add_component(alarm)
        calendar.add_component(event)
    return bytes(calendar.to_ical())


def summary(interview: Interview) -> str:
    return ", ".join(part for part in (interview.title, interview.company) if part)


def google_link(interview: Interview) -> str:
    """Opens Google Calendar with everything filled in. Nothing is sent until it is pressed."""
    stamps = [f"{at.astimezone(UTC):%Y%m%dT%H%M%SZ}" for at in (interview.start, interview.end)]
    values = {"action": "TEMPLATE", "text": summary(interview), "dates": "/".join(stamps)}
    if interview.place:
        values["location"] = interview.place
    return str(httpx.URL("https://calendar.google.com/calendar/render", params=values))
