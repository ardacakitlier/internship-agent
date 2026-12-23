"""The student writes when an interview is, in Turkish or English."""

from datetime import UTC, datetime, timedelta

import pytest

from internship_agent.agenda import WARSAW
from internship_agent.when import WhenError, read_when

# A Wednesday.
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW)


@pytest.mark.parametrize(
    ("text", "start", "end", "place"),
    [
        ("14.01 15:30-16:15 Google Meet", "2027-01-14 15:30", "16:15", "Google Meet"),
        ("14.01.2027 15:30", "2027-01-14 15:30", "16:30", ""),
        ("30/12 9.00 – 9.45", "2026-12-30 09:00", "09:45", ""),
        ("2027-02-03 08:05, Prosta 20", "2027-02-03 08:05", "09:05", "Prosta 20"),
        ("14 Ocak 15:30", "2027-01-14 15:30", "16:30", ""),
        ("3 şubat saat 10:00 ofis", "2027-02-03 10:00", "11:00", "ofis"),
        ("14 January 2027 at 15:30", "2027-01-14 15:30", "16:30", ""),
        ("bugün 18:00", "2026-12-23 18:00", "19:00", ""),
        ("Yarın 10:00\nhttps://meet.example.com/a-b", "2026-12-24 10:00", "11:00",
         "https://meet.example.com/a-b"),
        ("tomorrow, 10:00", "2026-12-24 10:00", "11:00", ""),
        ("Cuma 09:30", "2026-12-25 09:30", "10:30", ""),
        ("friday 09:30", "2026-12-25 09:30", "10:30", ""),
        ("çarşamba 13:00", "2026-12-30 13:00", "14:00", ""),
    ],
)  # fmt: skip
def test_a_time_is_read(text: str, start: str, end: str, place: str) -> None:
    when = read_when(text, NOW)
    assert f"{when.start.astimezone(WARSAW):%Y-%m-%d %H:%M}" == start
    assert f"{when.end.astimezone(WARSAW):%H:%M}" == end
    assert when.place == place


@pytest.mark.parametrize(
    "text",
    ["", "thanks", "15:30", "14.01", "31.02 10:00", "14.01 25:00", "14.01 15:30-15:00",
     "14 cats 10:00", "32.01 10:00", "14.13 10:00", "9999-99-99 10:00"],
)  # fmt: skip
def test_anything_else_is_not_guessed(text: str) -> None:
    with pytest.raises(WhenError) as error:
        read_when(text, NOW)
    assert error.value.problem == "unclear"


@pytest.mark.parametrize(
    "text", ["22.12 10:00", "bugün 09:00", "14.01.2026 15:30", "01.11 10:00", "2020-01-01 10:00"]
)
def test_the_past_is_refused(text: str) -> None:
    """Also without a year: '22.12' on the 23rd is a slip and not next December."""
    with pytest.raises(WhenError) as error:
        read_when(text, NOW)
    assert error.value.problem == "past"


def test_the_clock_is_the_one_in_warsaw_in_summer_and_winter() -> None:
    winter = read_when("26.03.2027 10:00", NOW).start
    summer = read_when("29.03.2027 10:00", NOW).start
    assert (winter.astimezone(UTC).hour, summer.astimezone(UTC).hour) == (9, 8)


def test_an_hour_that_the_clock_skips_is_asked_about() -> None:
    now = datetime(2027, 3, 1, 12, tzinfo=UTC)
    for text in ("28.03.2027 02:30", "28.03.2027 01:00-02:30"):
        with pytest.raises(WhenError) as caught:
            read_when(text, now)
        assert caught.value.problem == "unclear"
    when = read_when("28.03.2027 01:30", now)
    assert when.end.astimezone(UTC) - when.start.astimezone(UTC) == timedelta(hours=1)


def test_a_leap_day_without_a_year_is_not_a_crash() -> None:
    now = datetime(2028, 6, 1, tzinfo=WARSAW)
    with pytest.raises(WhenError):
        read_when("29.02 10:00", now)
