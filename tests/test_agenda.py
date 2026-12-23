"""Real days: what is on them, what clashes, what stays free, and the usual week behind them."""

from datetime import UTC, date, datetime, timedelta

import pytest

from internship_agent.agenda import (
    WARSAW,
    CalendarEvent,
    Interview,
    conflicts,
    due_reminder,
    entries,
    free_stretches,
    regular_blocks,
    with_timetable,
)

MONDAY = date(2027, 1, 11)
NOW = datetime(2027, 1, 11, 7, 0, tzinfo=WARSAW)


def at(day: int, clock: str) -> datetime:
    """In January 2027, as it is stored."""
    hour, minute = map(int, clock.split(":"))
    return datetime(2027, 1, day, hour, minute, tzinfo=WARSAW).astimezone(UTC)


def event(title: str, day: int, start: str, end: str, **more) -> CalendarEvent:
    return CalendarEvent(title, at(day, start), at(day, end), **more)


def interview(day: int, start: str, end: str, job_id: int = 1, **more) -> Interview:
    return Interview(job_id, job_id, "Python Intern", "Acme", at(day, start), at(day, end), **more)


def weekly(title: str, day: int, start: str, end: str, times: int) -> list[CalendarEvent]:
    first = event(title, day, start, end)
    return [
        CalendarEvent(title, *(
            (moment.astimezone(WARSAW) + timedelta(weeks=week)).astimezone(UTC)
            for moment in (first.start, first.end)
        ))
        for week in range(times)
    ]  # fmt: skip


def test_a_week_brings_everything_together(profile) -> None:
    dentist, meeting = event("Dentist", 13, "09:00", "10:00"), interview(12, "17:00", "18:00")
    found = entries(profile.weekly_busy, [dentist], [meeting], MONDAY, 7)
    assert [(one.kind, one.title, f"{one.start:%a %H:%M}") for one in found] == [
        ("class", "classes", "Mon 08:00"),
        ("class", "classes", "Tue 08:00"),
        ("interview", "Python Intern", "Tue 17:00"),
        ("event", "Dentist", "Wed 09:00"),
    ]


def test_a_class_that_was_also_imported_is_there_once(profile) -> None:
    found = entries(profile.weekly_busy, [event("Algorithms", 11, "08:00", "14:00")], [], MONDAY, 1)
    assert [(one.kind, one.title) for one in found] == [("event", "Algorithms")]


def test_an_event_that_blocks_nothing_does_not_hide_a_class(profile) -> None:
    monday = date(2027, 1, 11)
    (own,) = entries(profile.weekly_busy, [], [], monday, 1)
    idea = CalendarEvent("Idea", own.start, own.end, is_busy=False)
    found = entries(profile.weekly_busy, [idea], [], monday, 1)
    assert sorted(one.kind for one in found) == ["class", "event"]


def test_an_interview_that_came_back_from_google_is_no_conflict(profile) -> None:
    planned = interview(13, "10:00", "11:00")
    copy = event("Python Intern · Acme", 13, "10:00", "11:00")
    found = entries(profile.weekly_busy, [copy], [planned], MONDAY, 7)
    assert [one.kind for one in found if one.start.day == 13] == ["interview"]


def test_conflicts_are_real_overlaps(profile) -> None:
    events = [
        event("Ends before", 13, "09:00", "10:00"),
        event("Overlaps", 13, "10:30", "12:00"),
        event("Starts after", 13, "11:00", "12:00"),
        event("Birthday", 13, "00:00", "23:59", is_all_day=True, is_busy=False),
        event("Tentative", 13, "10:00", "11:00", is_busy=False),
    ]
    mine, other = interview(13, "10:00", "11:00"), interview(13, "10:45", "11:30", job_id=2)
    found = entries(profile.weekly_busy, events, [mine, other], MONDAY, 7)
    clashing = conflicts(mine.start, mine.end, found, mine.job_id)
    assert [one.title for one in clashing] == ["Overlaps", "Python Intern"]
    assert clashing[1].job_id == 2


def hours(stretches: list) -> list[str]:
    return [f"{start:%H:%M}-{end:%H:%M}" for start, end in stretches]


def test_free_time_lies_between_everything(profile) -> None:
    events = [
        event("A", 13, "09:00", "10:00"), event("Inside A", 13, "09:15", "09:30"),
        event("Leaves a quarter", 13, "10:15", "11:00"), event("B", 13, "15:00", "19:00"),
    ]  # fmt: skip
    found = entries(profile.weekly_busy, events, [], MONDAY, 7)
    wednesday = date(2027, 1, 13)
    assert hours(free_stretches(profile, found, wednesday)) == ["08:00-09:00", "11:00-15:00"]
    now = at(13, "11:07")
    assert hours(free_stretches(profile, found, wednesday, now)) == ["11:15-15:00"]
    assert hours(free_stretches(profile, found, wednesday, at(13, "20:00"))) == []
    assert hours(free_stretches(profile, found, date(2027, 1, 14))) == ["08:00-18:00"]


def test_an_event_over_midnight_blocks_both_days(profile) -> None:
    trip = CalendarEvent("Trip", at(13, "16:00"), at(14, "10:00"))
    found = entries(profile.weekly_busy, [trip], [], MONDAY, 7)
    assert hours(free_stretches(profile, found, date(2027, 1, 13))) == ["08:00-16:00"]
    assert hours(free_stretches(profile, found, date(2027, 1, 14))) == ["10:00-18:00"]


def test_what_comes_back_every_week_is_the_timetable(profile) -> None:
    events = [
        *weekly("Databases", 13, "10:15", "11:45", times=5),
        *weekly("Two lectures", 14, "10:00", "12:00", times=2),
        *weekly("Saturday run", 16, "08:00", "09:00", times=5),
        event("Dentist", 15, "09:00", "10:00"),
    ]
    blocks = regular_blocks(events, NOW)
    assert {day: [str(b.label) for b in found] for day, found in blocks.items()} == {
        "wed": ["Databases"]
    }
    merged = with_timetable(profile, events, NOW)
    assert [f"{b.start:%H:%M}" for b in merged.weekly_busy["wed"]] == ["10:15"]
    assert merged.weekly_busy["mon"] == profile.weekly_busy["mon"]
    assert merged.judging_key() != profile.judging_key(), "listings are judged again"
    assert "wed" not in profile.weekly_busy, "the student's own profile stays as it is"


def test_the_timetable_survives_the_clock_change(profile) -> None:
    """The last Sunday of March: 10:15 in Warsaw is another time in UTC afterwards."""
    start = datetime(2027, 3, 16, 10, 15, tzinfo=WARSAW)
    events = [
        CalendarEvent("Lab", moment.astimezone(UTC), (moment + timedelta(hours=1)).astimezone(UTC))
        for moment in (start + timedelta(weeks=week) for week in range(3))
    ]
    assert len({one.start.hour for one in events}) == 2
    assert list(regular_blocks(events, datetime(2027, 3, 15, tzinfo=UTC))) == ["tue"]


def test_a_term_that_is_over_keeps_nobody_busy() -> None:
    events = weekly("Databases", 13, "10:15", "11:45", times=3)
    assert regular_blocks(events, NOW)
    assert not regular_blocks(events, at(28, "12:00"))


def test_a_profile_without_imported_calendars_is_untouched(profile) -> None:
    assert with_timetable(profile, [], NOW) is profile


@pytest.mark.parametrize(
    ("hours_before", "reminded", "expected"),
    [(25, None, None), (24, None, 24), (10, None, 24), (10, 24, None), (2, 24, 2), (1, 2, None),
     (1, None, 2), (0, 24, None), (-1, None, None)],
)  # fmt: skip
def test_reminders(hours_before: int, reminded: int | None, expected: int | None) -> None:
    planned = interview(20, "12:00", "13:00", reminded=reminded)
    assert due_reminder(planned, planned.start - timedelta(hours=hours_before)) == expected
