"""Works out how many hours a week are left for an internship.

Everything is counted in whole minutes. Rounded hours are only for showing.
"""

import math
from datetime import time

from .profile import WEEKDAYS, Profile

SHORTEST_SHIFT_HOURS = 4.0
LONGEST_SHIFT_HOURS = 8.0


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _longest_free(profile: Profile, day_index: int, travel: int = 0) -> int:
    """Longest stretch on that day, in minutes, after travelling to and from the office.

    The trip begins when a class ends, and has to be over when the next one begins. Between
    work_start and work_end it takes some of the free time. What falls outside costs nothing, so
    a class that ends just before work_start only costs the rest of the trip.
    """
    opens, closes = _minutes(profile.work_start), _minutes(profile.work_end)
    blocks = sorted(
        (_minutes(b.start), _minutes(b.end))
        for b in profile.weekly_busy.get(WEEKDAYS[day_index], [])
    )
    best, free_from = 0, opens
    for start, end in blocks:
        best = max(best, min(start - travel, closes) - free_from)
        free_from = max(free_from, end + travel)
    return max(best, closes - free_from)


def longest_free_slot(profile: Profile, day_index: int, travel_minutes: int = 0) -> float:
    return _longest_free(profile, day_index, travel_minutes) / 60


def counted_hours(slot: float) -> float:
    """What a free stretch adds to the week: too short is nothing, and no shift is endless."""
    return min(slot, LONGEST_SHIFT_HOURS) if slot >= SHORTEST_SHIFT_HOURS else 0


def _counted(minutes: int) -> int:
    return round(counted_hours(minutes / 60) * 60)


def available_weekly_hours(
    profile: Profile, travel_minutes: int = 0, office_days: int = len(WEEKDAYS)
) -> float:
    return available_weekly_minutes(profile, travel_minutes, office_days) / 60


def available_weekly_minutes(
    profile: Profile, travel_minutes: int = 0, office_days: int = len(WEEKDAYS)
) -> int:
    """Time free for work, ignoring gaps too short to be worth a shift.

    With fewer office days, the student goes there when the trip costs the least. Only a day that
    leaves time for a shift after the trip can be one of them.
    """
    days = range(len(WEEKDAYS))
    at_home = [_counted(_longest_free(profile, day)) for day in days]
    after_trip = [_counted(_longest_free(profile, day, travel_minutes)) for day in days]
    lost = sorted(all_ - left for all_, left in zip(at_home, after_trip, strict=True) if left)
    if len(lost) < office_days:
        return sum(after_trip)  # every shift has to be in the office
    return sum(at_home) - sum(lost[:office_days])


def weekly_travel_hours(
    minutes: int, weekly_hours: int | None, office_days: int | None
) -> float | None:
    """There and back in a week, on the stated office days or on the fewest that hold the hours."""
    if office_days is None:
        if not weekly_hours:
            return None
        office_days = min(len(WEEKDAYS), math.ceil(weekly_hours / LONGEST_SHIFT_HOURS))
    return round(2 * minutes * office_days / 60, 1)
