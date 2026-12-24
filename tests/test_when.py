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


@pytest.mark.parametrize(
    "text",
    [
        # Twelve hours, or a part of the day
        "today 0:30 PM Meet",
        "tomorrow 2:30 PM Meet", "tomorrow 2:30pm", "tomorrow 2:30 p.m., Meet", "tomorrow 9:00 AM",
        "tomorrow 2:30 in the afternoon", "yarın 2:30 öğleden sonra Meet", "yarın 8:00 akşam Zoom",
        "tomorrow 15:00 Meet until 5 pm",
        # An end that is not written as a time
        "tomorrow 15:00-17 Meet", "tomorrow 15:00 - 17", "tomorrow 15:00-1730 Meet",
        "tomorrow 15:00 to 17 Meet", "tomorrow 15:00 to 17:00 Meet", "yarın 15:00\u201417:00 Zoom",
        "yarın 12:00-13:5 Zoom", "yarın 12:00-13:00-14:00", "yarın 15:00/17:00 Zoom",
        "yarın 14:30'dan 16:00'ya Zoom", "yarın 15:00 Zoom, 16:30'a kadar", "yarın 15:00 17",
        "yarın 15:00 Zoom - 17.00",
        # How long it takes
        "yarın 15:00 2 saat", "yarın 15:00 (90 dk) Zoom", "tomorrow 15:00 for 2 hours, Meet",
        # Another time zone, or seconds
        "tomorrow 14:30 UTC", "tomorrow 14:30 utc Meet", "tomorrow 14:30 (CET) Meet",
        "tomorrow 14:30 Google Meet UTC", "tomorrow 14:30 GMT+3", "tomorrow 14:30+01:00 Meet",
        "tomorrow 14:30 EST", "tomorrow 14:30 London time", "yarın 14:30 Türkiye saatiyle",
        "tomorrow 14:30Z", "tomorrow 14:30:00 Meet", "tomorrow 14:30 New York time",
        "tomorrow 2:30-3:30 PM Meet", "tomorrow 2:30 Meet PM", "tomorrow 12:00 noon, Meet",
        "yarın 15:00 gibi Zoom", "yarın 15:00'ten sonra", "yarın 15:00 Zoom, 16.30’a kadar",
        "yarın 12:00-13:00-14 Zoom",
    ],
)  # fmt: skip
def test_a_time_that_was_only_half_read_is_not_taken_for_a_place(text: str) -> None:
    with pytest.raises(WhenError) as error:
        read_when(text, NOW)
    assert error.value.problem == "unclear"


@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("yarın 10:00 3 Maja 12, Warszawa", "3 Maja 12, Warszawa"),
        ("tomorrow 10:00 5th floor, Prosta 20", "5th floor, Prosta 20"),
        ("yarın 10:00 4. kat, Prosta 20", "4. kat, Prosta 20"),
        ("tomorrow 10:00 Room 2.14", "Room 2.14"),
        ("tomorrow 10:00, ul. Złota 44/12", "ul. Złota 44/12"),
        ("yarın 10:00 - Prosta 20", "Prosta 20"),
        ("yarın 10:00-11:30 - Prosta 20", "Prosta 20"),
        ("tomorrow 10:00 West Tower", "West Tower"),
        ("tomorrow 10:00 WAT, Kaliskiego 2", "WAT, Kaliskiego 2"),
        ("tomorrow 10:00 Amsterdam office", "Amsterdam office"),
        ("tomorrow 10:00 PMI building", "PMI building"),
        ("yarın 10:00 Saat Kulesi", "Saat Kulesi"),
        ("yarın 10:00'da Zoom", "Zoom"),
        ("yarın saat 15:00’te Google Meet", "Google Meet"),
        ("yarın 10:00-11:30 - 3 Maja 12", "3 Maja 12"),
        ("yarın 10:00 — Prosta 20", "Prosta 20"),
        ("yarın 10:00 +48 600 700 800", "+48 600 700 800"),
        ("yarın 10:00 Telefon: +48600700800", "Telefon: +48600700800"),
        ("tomorrow 10:00 Room B-2.14", "Room B-2.14"),
        ("tomorrow 10:00 ul. Prosta 4H", "ul. Prosta 4H"),
        ("yarın 10:00 Sabahattin Ali Cad. 5", "Sabahattin Ali Cad. 5"),
        ("tomorrow 10:00 Zoom, ID 852 1234 5678", "Zoom, ID 852 1234 5678"),
        ("tomorrow 10:00 Z Tower, 2nd floor", "Z Tower, 2nd floor"),
        ("tomorrow 10:00 https://meet.google.com/abc-cet-xyz", "https://meet.google.com/abc-cet-xyz"),
        ("tomorrow 10:00 meet.google.com/utc-abcd-xyz", "meet.google.com/utc-abcd-xyz"),
        ("tomorrow 10:00 https://example.com:8443/j/12:30", "https://example.com:8443/j/12:30"),
    ],
)  # fmt: skip
def test_a_real_place_stays(text: str, place: str) -> None:
    when = read_when(text, NOW)
    assert f"{when.start.astimezone(WARSAW):%H:%M}" in text
    assert when.place == place
