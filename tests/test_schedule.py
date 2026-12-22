import pytest

from internship_agent.profile import BusyBlock, Profile
from internship_agent.schedule import available_weekly_hours, longest_free_slot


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


@pytest.mark.parametrize("text", ["8-14", "14:00-08:00 classes", "25:00-26:00", ""])
def test_bad_blocks_are_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        BusyBlock.parse(text)
