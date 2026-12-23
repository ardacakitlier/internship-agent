"""The week as the calendar page draws it. What overlaps and what is free comes from `agenda`."""

import re
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta

from ..agenda import (
    WARSAW,
    Entry,
    Interview,
    conflicts,
    entries,
    free_stretches,
    leave_home,
    midnight,
)
from ..ics import google_link
from ..profile import WEEKDAYS, Profile
from ..scoring import minutes_to
from ..store import LINKED_CALENDAR
from . import schemas
from .queries import ReadOnlyStore
from .views import as_time, web_link

_ADDRESS = re.compile(r"https?://\S+")
_DAY_MINUTES = 24 * 60
# Anything shorter is drawn as long as this, so that its name can be read.
_SHORTEST_DRAWN = 30


class Calendar:
    def __init__(self, store: ReadOnlyStore, profile: Profile | None, now: datetime) -> None:
        """`profile` is the one the student wrote, because imported classes are events here."""
        self._store = store
        self._classes = profile.weekly_busy if profile else {}
        self._now = now
        self._interviews = store.interviews()

    def week(self, profile: Profile, day: date | None) -> schemas.CalendarWeek:
        now = self._now.astimezone(WARSAW)
        chosen, today = day or now.date(), now.date()
        first = chosen - timedelta(days=chosen.weekday())
        found = self._entries(first, 7)
        days = [
            self._day(profile, first + timedelta(days=number), today, found) for number in range(7)
        ]
        drawn = [entry for one in days for entry in one.entries]
        return schemas.CalendarWeek(
            timezone=WARSAW.key,
            first_day=first,
            last_day=first + timedelta(days=6),
            previous_week=first - timedelta(days=7),
            next_week=first + timedelta(days=7),
            is_current=first <= today < first + timedelta(days=7),
            now=now.hour * 60 + now.minute,
            from_hour=min([profile.work_start.hour, *(one.top // 60 for one in drawn)]),
            to_hour=max(
                [
                    -(-(profile.work_end.hour * 60 + profile.work_end.minute) // 60),
                    *(-(-one.bottom // 60) for one in drawn),
                ]
            ),
            days=days,
            free_hours=round(sum(one.free_hours for one in days), 1),
            interviews=self.upcoming(),
            without_time=[
                schemas.InterviewWithoutTime(
                    job_id=stored.id, title=stored.job.title, company=stored.job.company
                )
                for stored in self._store.interviews_without_time()
            ],
            calendars=[
                schemas.ImportedCalendar(
                    name=None if saved.name == LINKED_CALENDAR else saved.name,
                    events=saved.events,
                    saved_at=as_time(saved.saved_at),
                )
                for saved in self._store.calendars()
            ],
        )

    def upcoming(self, job_id: int | None = None) -> list[schemas.PlannedInterview]:
        """Interviews that are not over, by time."""
        return [
            self._planned(one)
            for one in self._interviews
            if one.end > self._now and job_id in {None, one.job_id}
        ]

    def _entries(self, first: date, days: int) -> list[Entry]:
        end = midnight(first + timedelta(days=days))
        events = self._store.calendar_events(midnight(first), end)
        return entries(self._classes, events, self._interviews, first, days)

    def _planned(self, interview: Interview) -> schemas.PlannedInterview:
        start, end = interview.start.astimezone(WARSAW), interview.end.astimezone(WARSAW)
        others = self._entries(start.date(), 2)
        stored = self._store.job(interview.job_id)
        minutes = minutes_to(interview, stored) if stored else None
        return schemas.PlannedInterview(
            job_id=interview.job_id,
            title=interview.title,
            company=interview.company,
            day=start.date(),
            start=f"{start:%H:%M}",
            end=f"{end:%H:%M}",
            place=interview.place,
            link=_link(interview.place),
            travel_minutes=minutes,
            leave_at=None if minutes is None else f"{leave_home(interview, minutes):%H:%M}",
            google_link=google_link(interview),
            clashes=_clashes(interview, others),
        )

    def _day(
        self, profile: Profile, day: date, today: date, found: Sequence[Entry]
    ) -> schemas.CalendarDay:
        start, end = midnight(day), midnight(day + timedelta(days=1))
        here = [one for one in found if one.start < end and start < one.end]
        timed = [one for one in here if not one.is_all_day]
        free: list[tuple[datetime, datetime]] = []
        if day >= today and day.weekday() < len(WEEKDAYS):
            free = free_stretches(profile, found, day, self._now)
        return schemas.CalendarDay(
            day=day,
            is_today=day == today,
            is_past=day < today,
            all_day=[one.title for one in here if one.is_all_day],
            entries=_draw(timed, found, day),
            free=[
                schemas.FreeTime(
                    start=f"{begins:%H:%M}",
                    end=f"{ends:%H:%M}",
                    top=_minute(begins, day),
                    bottom=_minute(ends, day),
                )
                for begins, ends in free
            ],
            free_hours=round(
                sum((ends - begins).total_seconds() for begins, ends in free) / 3600, 1
            ),
        )


def _minute(moment: datetime, day: date) -> int:
    """Minutes of the clock after midnight, within this day."""
    if moment.date() < day:
        return 0
    return moment.hour * 60 + moment.minute if moment.date() == day else _DAY_MINUTES


def _draw(timed: Iterable[Entry], found: Sequence[Entry], day: date) -> list[schemas.CalendarEntry]:
    """Things at the same time stand side by side, each in the first lane that is empty."""
    drawn: list[schemas.CalendarEntry] = []
    group: list[schemas.CalendarEntry] = []
    lanes: list[int] = []  # where each lane of the group ends
    for one in timed:
        top = min(_minute(one.start, day), _DAY_MINUTES - _SHORTEST_DRAWN)
        bottom = max(_minute(one.end, day), top + _SHORTEST_DRAWN)
        if lanes and top >= max(lanes):
            _close(group, len(lanes))
            group, lanes = [], []
        lane = next((number for number, end in enumerate(lanes) if end <= top), len(lanes))
        lanes[lane : lane + 1] = [bottom]
        entry = schemas.CalendarEntry(
            kind=one.kind,
            title=one.title,
            start=f"{one.start:%H:%M}" if one.start.date() == day else "00:00",
            end=f"{one.end:%H:%M}" if one.end.date() == day else "24:00",
            place=one.place,
            link=_link(one.place),
            is_busy=one.is_busy,
            job_id=one.job_id,
            clashes=_clashes(one, found) if one.kind == "interview" else [],
            top=top,
            bottom=bottom,
            lane=lane,
            lanes=1,
        )
        group.append(entry)
        drawn.append(entry)
    _close(group, len(lanes))
    return drawn


def _close(group: list[schemas.CalendarEntry], lanes: int) -> None:
    for entry in group:
        entry.lanes = lanes


def _clashes(interview: Interview | Entry, others: Iterable[Entry]) -> list[schemas.Clash]:
    return [
        schemas.Clash(title=one.title, start=f"{one.start:%H:%M}", end=f"{one.end:%H:%M}")
        for one in conflicts(interview.start, interview.end, others, interview.job_id)
    ]


def _link(place: str) -> str | None:
    """The address of an online meeting, when the place names one."""
    found = _ADDRESS.search(place)
    return web_link(found[0].rstrip(".,;)>")) if found else None
