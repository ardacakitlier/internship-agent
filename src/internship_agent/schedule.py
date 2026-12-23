"""Works out how many hours a week are left for an internship."""

import math
from datetime import time

from .profile import WEEKDAYS, Profile

SHORTEST_SHIFT_HOURS = 4.0
LONGEST_SHIFT_HOURS = 8.0


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def longest_free_slot(profile: Profile, day_index: int, travel_minutes: int = 0) -> float:
    """Longest stretch on that day, in hours, after travelling to and from the office.

    Travel on the side of a busy block eats into the slot. At the edges of the day it does not,
    because that trip happens before work_start or after work_end.
    """
    day_start, day_end = _minutes(profile.work_start), _minutes(profile.work_end)
    blocks = sorted(
        (_minutes(b.start), _minutes(b.end))
        for b in profile.weekly_busy.get(WEEKDAYS[day_index], [])
    )
    best = 0
    cursor = day_start
    for start, end in [*blocks, (day_end, day_end)]:
        slot_end = min(start, day_end)
        length = slot_end - cursor
        if cursor > day_start:
            length -= travel_minutes
        if slot_end < day_end:
            length -= travel_minutes
        best = max(best, length)
        cursor = max(cursor, end)
    return best / 60


def counted_hours(slot: float) -> float:
    """What a free stretch adds to the week: too short is nothing, and no shift is endless."""
    return min(slot, LONGEST_SHIFT_HOURS) if slot >= SHORTEST_SHIFT_HOURS else 0


def available_weekly_hours(
    profile: Profile, travel_minutes: int = 0, office_days: int = len(WEEKDAYS)
) -> float:
    """Hours free for work, ignoring gaps too short to be worth a shift.

    With fewer office days, the student goes there when the trip costs the least. Only a day that
    leaves time for a shift after the trip can be one of them.
    """
    days = range(len(WEEKDAYS))
    at_home = [counted_hours(longest_free_slot(profile, day)) for day in days]
    after_trip = [counted_hours(longest_free_slot(profile, day, travel_minutes)) for day in days]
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
