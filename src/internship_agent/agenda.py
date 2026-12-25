"""What happens when: classes, events from other calendars, and interviews, in Warsaw time.

`schedule.py` answers what a usual week leaves for work. This module looks at real days.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from .profile import WEEKDAYS, BusyBlock, Profile, Weekday

_EARLY = timedelta(minutes=10)  # nobody wants to arrive at an interview on the minute
WARSAW = ZoneInfo("Europe/Warsaw")
# How long before an interview Telegram reminds, in hours.
REMINDERS = (24, 2)
SHORTEST_FREE = timedelta(minutes=30)
# An event is a part of the usual week when it takes place this often in this time.
_REGULAR_TIMES = 3
_LOOK_BACK, _LOOK_AHEAD = timedelta(days=14), timedelta(days=90)

EntryKind = Literal["class", "event", "interview"]


def overdue_since(now: datetime, run_at: str | None, last_run: str | None) -> date | None:
    """The day of the last daily run that was finished, when at least one whole day went by without
    another one. None also when there is no daily search, or when it has never finished.
    """
    if run_at is None or last_run is None:
        return None
    try:
        last = date.fromisoformat(last_run)
    except ValueError:
        return None
    return last if last < now.astimezone(WARSAW).date() - timedelta(days=1) else None


@dataclass(frozen=True)
class CalendarEvent:
    """Something from a calendar that the student imported."""

    title: str
    start: datetime
    end: datetime
    place: str = ""
    is_all_day: bool = False
    # A holiday or a birthday fills a day of the calendar, but does not take its time.
    is_busy: bool = True


@dataclass(frozen=True)
class Interview:
    id: int
    job_id: int
    title: str
    company: str
    start: datetime
    end: datetime
    place: str = ""
    reminded: int | None = None  # the shortest notice that was already given, in hours


@dataclass(frozen=True)
class Entry:
    """One thing on the calendar, whatever it came from. Times are in Warsaw."""

    kind: EntryKind
    title: str
    start: datetime
    end: datetime
    place: str = ""
    is_all_day: bool = False
    is_busy: bool = True
    job_id: int | None = None

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return self.is_busy and self.start < end and start < self.end


def leave_home(interview: Interview, minutes: int) -> datetime:
    return (interview.start - timedelta(minutes=minutes) - _EARLY).astimezone(WARSAW)


def midnight(day: date) -> datetime:
    return datetime.combine(day, time(), WARSAW)


def entries(
    classes: Mapping[Weekday, Sequence[BusyBlock]],
    events: Iterable[CalendarEvent],
    interviews: Iterable[Interview],
    first: date,
    days: int,
) -> list[Entry]:
    """Everything in these days, by time. `classes` are those of the profile, not the imported."""
    interviews = list(interviews)
    imported = [
        Entry(
            "event", event.title, _local(event.start), _local(event.end), event.place,
            is_all_day=event.is_all_day, is_busy=event.is_busy,
        )
        for event in events
        if not any(_is_copy(event, interview) for interview in interviews)
    ]  # fmt: skip
    taken = {(entry.start, entry.end) for entry in imported if entry.is_busy}
    # A class that is in the profile and in an imported timetable is one class.
    own = [one for one in _on_days(classes, first, days) if (one.start, one.end) not in taken]
    planned = [
        Entry("interview", one.title, _local(one.start), _local(one.end), one.place,
              job_id=one.job_id)
        for one in interviews
    ]  # fmt: skip
    start, end = midnight(first), midnight(first + timedelta(days=days))
    found = [one for one in (*own, *imported, *planned) if one.start < end and start < one.end]
    return sorted(found, key=lambda one: (one.start, one.end, one.title))


def _local(moment: datetime) -> datetime:
    return moment.astimezone(WARSAW)


def _is_copy(event: CalendarEvent, interview: Interview) -> bool:
    """The student added the interview to their own calendar, and that calendar came back."""
    return event.start == interview.start and interview.title.lower() in event.title.lower()


def _on_days(
    classes: Mapping[Weekday, Sequence[BusyBlock]], first: date, days: int
) -> Iterable[Entry]:
    for day in (first + timedelta(days=number) for number in range(days)):
        if day.weekday() < len(WEEKDAYS):
            for block in classes.get(WEEKDAYS[day.weekday()], []):
                start = datetime.combine(day, block.start, WARSAW)
                yield Entry("class", block.label, start, datetime.combine(day, block.end, WARSAW))


def conflicts(
    start: datetime, end: datetime, others: Iterable[Entry], job_id: int | None = None
) -> list[Entry]:
    """What takes place at the same time, without the interview of this application itself."""
    return [
        other
        for other in others
        if other.overlaps(start, end) and (job_id is None or other.job_id != job_id)
    ]


def free_stretches(
    profile: Profile, others: Iterable[Entry], day: date, earliest: datetime | None = None
) -> list[tuple[datetime, datetime]]:
    """The free time between work_start and work_end of that day, from half an hour on."""
    cursor = datetime.combine(day, profile.work_start, WARSAW)
    day_end = datetime.combine(day, profile.work_end, WARSAW)
    if earliest:
        cursor = max(cursor, _next_quarter(_local(earliest)))
    found = []
    busy = sorted((one.start, one.end) for one in others if one.overlaps(cursor, day_end))
    for start, end in [*busy, (day_end, day_end)]:
        if start - cursor >= SHORTEST_FREE:
            found.append((cursor, start))
        cursor = max(cursor, end)
    return found


def _next_quarter(moment: datetime) -> datetime:
    whole = moment.replace(minute=moment.minute // 15 * 15, second=0, microsecond=0)
    return whole if whole == moment else whole + timedelta(minutes=15)


def regular_blocks(
    events: Iterable[CalendarEvent], now: datetime
) -> dict[Weekday, list[BusyBlock]]:
    """The usual week in an imported timetable: what comes back at the same time of the week.

    One lecture that is moved or cancelled does not change it, and neither does a single trip.
    A timetable that has ended gives nothing, because those classes are over.
    """
    dates: dict[tuple[Weekday, time, time], set[date]] = defaultdict(set)
    titles: dict[tuple[Weekday, time, time], str] = {}
    for event in events:
        start, end = _local(event.start), _local(event.end)
        is_on_one_day = start.date() == end.date() and start < end
        if not event.is_busy or not is_on_one_day or start.weekday() >= len(WEEKDAYS):
            continue
        if now - _LOOK_BACK <= start <= now + _LOOK_AHEAD:
            key = (WEEKDAYS[start.weekday()], start.time(), end.time())
            dates[key].add(start.date())
            titles.setdefault(key, event.title)
    blocks: dict[Weekday, list[BusyBlock]] = {day: [] for day in WEEKDAYS}
    for (day, begins, ends), found in sorted(dates.items(), key=lambda item: item[0][1:]):
        if len(found) >= _REGULAR_TIMES and max(found) >= _local(now).date():
            label = titles[day, begins, ends]
            blocks[day].append(BusyBlock(start=begins, end=ends, label=label))
    return {day: found for day, found in blocks.items() if found}


def with_timetable(profile: Profile, events: Iterable[CalendarEvent], now: datetime) -> Profile:
    """The profile that listings are judged with: its own classes and the imported timetable."""
    imported = regular_blocks(events, now)
    if not imported:
        return profile
    merged = {
        day: _merge(profile.weekly_busy.get(day, []), imported.get(day, [])) for day in WEEKDAYS
    }
    return profile.model_copy(update={"weekly_busy": {d: b for d, b in merged.items() if b}})


def _merge(own: Sequence[BusyBlock], imported: Sequence[BusyBlock]) -> list[BusyBlock]:
    taken = {(block.start, block.end) for block in imported}
    return [*(block for block in own if (block.start, block.end) not in taken), *imported]


def due_reminder(interview: Interview, now: datetime) -> int | None:
    """The notice to give now, in hours. Only the shortest one, when several were missed."""
    if now >= interview.start:
        return None
    due = shortest_notice(interview.start, now)
    if due is None or (interview.reminded is not None and interview.reminded <= due):
        return None
    return due


def shortest_notice(start: datetime, now: datetime) -> int | None:
    return min(
        (hours for hours in REMINDERS if start - timedelta(hours=hours) <= now), default=None
    )
