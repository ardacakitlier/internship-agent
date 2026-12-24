from datetime import time

import pytest

from internship_agent.profile import BusyBlock, Profile
from internship_agent.schedule import (
    available_weekly_hours,
    counted_hours,
    longest_free_slot,
    weekly_travel_hours,
)


def test_free_day_is_the_whole_window(profile: Profile) -> None:
    assert longest_free_slot(profile, day_index=2, travel_minutes=60) == 10


def test_travel_after_class_shortens_the_slot(profile: Profile) -> None:
    assert longest_free_slot(profile, day_index=0) == 4
    assert longest_free_slot(profile, day_index=0, travel_minutes=30) == 3.5


def test_weekly_hours_skip_short_gaps(profile: Profile) -> None:
    # Monday afternoon counts only while it is at least 4 hours. Wed-Fri are capped at 8 each.
    assert available_weekly_hours(profile) == 28
    assert available_weekly_hours(profile, travel_minutes=30) == 24


def test_evening_training_after_work_does_not_matter(profile: Profile) -> None:
    profile.weekly_busy["wed"] = [BusyBlock.parse("18:30-20:00 gym")]
    assert longest_free_slot(profile, day_index=2, travel_minutes=30) == 10


def week(profile: Profile, **days: list[str]) -> Profile:
    blocks = {day: [BusyBlock.parse(text) for text in texts] for day, texts in days.items()}
    return profile.model_copy(update={"weekly_busy": blocks})


@pytest.mark.parametrize(
    ("slot", "counted"), [(0, 0), (3.99, 0), (4, 4), (6.5, 6.5), (8, 8), (10, 8)]
)
def test_a_day_counts_between_its_shortest_and_longest_shift(slot: float, counted: float) -> None:
    assert counted_hours(slot) == counted


def test_the_week_of_the_demo(profile: Profile) -> None:
    """Free: 6, 5, 2, 6 and 10 hours. Counted: 6, 5, 0, 6 and 8, and a trip takes some of it."""
    busy = week(
        profile,
        mon=["08:00-12:00 lectures"],
        tue=["13:00-17:00 labs"],
        wed=["09:00-13:00 lectures", "14:00-16:00 project"],
        thu=["08:00-12:00 seminar"],
    )
    assert [longest_free_slot(busy, day) for day in range(5)] == [6, 5, 2, 6, 10]
    assert available_weekly_hours(busy) == 25
    assert available_weekly_hours(busy, travel_minutes=20) == pytest.approx(24)


def test_only_the_longest_of_several_free_periods_counts(profile: Profile) -> None:
    busy = week(profile, mon=["10:00-11:00 a", "15:30-16:30 b"])  # free: 2, 4.5 and 1.5 hours
    assert longest_free_slot(busy, day_index=0) == 4.5


@pytest.mark.parametrize(
    "blocks",
    [
        ["08:00-12:00 a", "10:00-14:00 b"],
        ["10:00-14:00 b", "08:00-12:00 a"],
        ["08:00-14:00 a", "09:00-10:00 inside"],
        ["08:00-14:00 a", "08:00-14:00 twice"],
    ],
)
def test_overlapping_events_are_not_subtracted_twice(profile: Profile, blocks) -> None:
    assert longest_free_slot(week(profile, mon=blocks), day_index=0) == 4


def test_an_empty_week_is_five_long_shifts(profile: Profile) -> None:
    assert available_weekly_hours(week(profile)) == 40
    assert available_weekly_hours(week(profile, mon=[], tue=[])) == 40
    full = ["08:00-18:00 classes"]
    busy = week(profile, mon=full, tue=full, wed=full, thu=full, fri=full)
    assert available_weekly_hours(busy) == 0


@pytest.mark.parametrize("text", ["8-14", "14:00-08:00 classes", "25:00-26:00", ""])
def test_bad_blocks_are_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        BusyBlock.parse(text)


def test_office_days_are_the_ones_where_the_trip_costs_least(profile: Profile) -> None:
    busy = week(profile, mon=["08:00-12:00 a"], tue=["08:00-13:00 b"])  # free: 6, 5, 10, 10, 10
    assert available_weekly_hours(busy) == 35
    assert available_weekly_hours(busy, travel_minutes=60) == 33
    assert available_weekly_hours(busy, travel_minutes=60, office_days=4) == 34
    assert available_weekly_hours(busy, travel_minutes=60, office_days=3) == 35


def test_a_day_full_of_classes_is_no_office_day(profile: Profile) -> None:
    full = ["08:00-18:00 classes"]
    busy = week(profile, mon=full, tue=["08:00-12:00 a"], wed=["08:00-13:00 b"])  # 0, 6, 5, 10, 10
    assert available_weekly_hours(busy, travel_minutes=60, office_days=1) == 27
    assert available_weekly_hours(busy, travel_minutes=60, office_days=4) == 25
    busy = week(profile, mon=full, tue=full, wed=full, thu=full, fri=["08:00-13:00 b"])
    assert available_weekly_hours(busy, travel_minutes=60, office_days=1) == 4


def test_too_few_days_for_the_office_leave_only_shifts_there(profile: Profile) -> None:
    short = ["08:00-13:30 classes"]  # 4.5 hours are left, and none after a trip of an hour
    busy = week(profile, mon=short, tue=short, wed=short, thu=short)
    assert available_weekly_hours(busy) == 26
    assert available_weekly_hours(busy, travel_minutes=60, office_days=1) == 26
    assert available_weekly_hours(busy, travel_minutes=60, office_days=2) == 8


@pytest.mark.parametrize(
    ("weekly_hours", "office_days", "travel"),
    [(None, 2, 2.0), (40, 2, 2.0), (20, None, 3.0), (40, None, 5.0), (None, None, None)],
)
def test_time_on_the_way_in_a_week(weekly_hours, office_days, travel) -> None:
    """30 minutes each way. 20 hours need three days of at most eight."""
    assert weekly_travel_hours(30, weekly_hours, office_days) == travel


def every_day(profile: Profile, *blocks: str) -> Profile:
    """Work from 09:00 to 17:00, and the same classes on every day."""
    hours = {"work_start": time(9), "work_end": time(17)}
    days = {day: list(blocks) for day in ("mon", "tue", "wed", "thu", "fri")}
    return week(profile, **days).model_copy(update=hours)


@pytest.mark.parametrize(
    ("block", "travel", "slot"),
    [
        ("08:00-09:00 ends when work begins", 30, 7.5),
        ("07:45-08:45 ends a quarter before", 30, 7.75),
        ("07:30-08:30 leaves just enough time", 30, 8),
        ("07:00-08:00 ends long before", 30, 8),
        ("08:30-09:30 goes on into it", 30, 7),
        ("17:00-18:00 begins when work ends", 30, 7.5),
        ("17:15-18:00 begins a quarter after", 30, 7.75),
        ("17:30-18:30 leaves just enough time", 30, 8),
        ("18:00-19:00 begins long after", 30, 8),
        ("08:00-09:00 but no trip", 0, 8),
    ],
)
def test_the_trip_beside_a_class_at_the_edge_of_the_day(profile, block, travel, slot) -> None:
    busy = every_day(profile, block)
    assert longest_free_slot(busy, day_index=0, travel_minutes=travel) == slot
    assert available_weekly_hours(busy, travel) == 5 * slot


def test_the_trip_beside_an_early_class_on_some_days_only(profile: Profile) -> None:
    busy = every_day(profile, "08:00-09:00 class")
    assert available_weekly_hours(busy) == 40, "at home, the class costs nothing"
    assert available_weekly_hours(busy, travel_minutes=30, office_days=2) == 39
    mixed = busy.model_copy(update={"weekly_busy": busy.weekly_busy | {"wed": []}})
    assert available_weekly_hours(mixed, travel_minutes=30, office_days=1) == 40
