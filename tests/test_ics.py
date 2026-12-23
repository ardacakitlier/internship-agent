"""Calendar files of others are read with care, and those written here can be read by others."""

import time
from datetime import UTC, date, datetime

import httpx
import icalendar
import pytest

from internship_agent import ics
from internship_agent.agenda import WARSAW, Interview
from internship_agent.ics import (
    CalendarError,
    download,
    google_link,
    read_calendar,
    write_calendar,
)

NOW = datetime(2026, 10, 1, tzinfo=UTC)
SECRET = "https://calendar.example.com/private-0123456789/basic.ics"


def calendar(*events: str) -> bytes:
    parts = "".join(
        f"BEGIN:VEVENT\nUID:{number}\nDTSTAMP:20260901T000000Z\n{event.strip()}\nEND:VEVENT\n"
        for number, event in enumerate(events)
    )
    text = f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:test\n{parts}END:VCALENDAR\n"
    return text.replace("\n", "\r\n").encode()


def local(content: bytes, now: datetime = NOW) -> list[tuple[str, str, str]]:
    return [
        (one.title, f"{one.start.astimezone(WARSAW):%Y-%m-%d %H:%M}",
         f"{one.end.astimezone(WARSAW):%H:%M}")
        for one in read_calendar(content, now)
    ]  # fmt: skip


def test_a_timetable_with_holidays_and_a_moved_lecture() -> None:
    content = calendar(
        """SUMMARY:Algorithms
DTSTART;TZID=Europe/Warsaw:20261005T081500
DTEND;TZID=Europe/Warsaw:20261005T094500
RRULE:FREQ=WEEKLY;COUNT=5
EXDATE;TZID=Europe/Warsaw:20261012T081500""",
    ).replace(
        b"END:VCALENDAR",
        b"BEGIN:VEVENT\r\nUID:0\r\nDTSTAMP:20260901T000000Z\r\nSUMMARY:Algorithms (moved)\r\n"
        b"RECURRENCE-ID;TZID=Europe/Warsaw:20261019T081500\r\n"
        b"DTSTART;TZID=Europe/Warsaw:20261020T120000\r\n"
        b"DTEND;TZID=Europe/Warsaw:20261020T133000\r\nEND:VEVENT\r\nEND:VCALENDAR",
    )
    assert local(content) == [
        ("Algorithms", "2026-10-05 08:15", "09:45"),
        ("Algorithms (moved)", "2026-10-20 12:00", "13:30"),
        # The clocks changed on October 25. The lecture did not.
        ("Algorithms", "2026-10-26 08:15", "09:45"),
        ("Algorithms", "2026-11-02 08:15", "09:45"),
    ]


@pytest.mark.parametrize(
    "start",
    ["DTSTART;TZID=Central European Standard Time:20261005T081500",  # Outlook
     "DTSTART:20261005T081500", "DTSTART;TZID=Mars/Base:20261005T081500",
     "DTSTART:20261005T061500Z"],
)  # fmt: skip
def test_every_way_to_write_a_time(start: str) -> None:
    content = calendar(f"SUMMARY:Lab\n{start}\nDURATION:PT1H30M")
    assert local(content) == [("Lab", "2026-10-05 08:15", "09:45")]


def test_what_takes_no_time_is_shown_but_not_busy() -> None:
    found = read_calendar(
        calendar(
            "SUMMARY:Christmas\nDTSTART;VALUE=DATE:20261224\nDTEND;VALUE=DATE:20261227",
            "SUMMARY:Maybe\nTRANSP:TRANSPARENT\nDTSTART:20261005T061500Z\nDURATION:PT1H",
            "SUMMARY:Lab\nDTSTART:20261006T061500Z\nDURATION:PT1H",
        ),
        NOW,
    )
    assert [(one.title, one.is_all_day, one.is_busy) for one in found] == [
        ("Maybe", False, False), ("Lab", False, True), ("Christmas", True, False),
    ]  # fmt: skip
    assert found[2].start.astimezone(WARSAW).date() == date(2026, 12, 24)


def test_one_bad_event_does_not_hide_the_others() -> None:
    good = "SUMMARY:Good\nDTSTART:20261005T061500Z\nDURATION:PT1H"
    content = calendar(
        "SUMMARY:No such date\nDTSTART:2026-10-05",
        "SUMMARY:No start",
        "SUMMARY:Off\nSTATUS:CANCELLED\nDTSTART:20261005T061500Z\nDURATION:PT1H",
        "SUMMARY:Every second\nDTSTART:20261005T061500Z\nRRULE:FREQ=SECONDLY",
        "SUMMARY:Every minute\nDTSTART:20261005T061500Z\nRRULE:FREQ=MINUTELY;INTERVAL=1",
        "SUMMARY:Bad rule\nDTSTART:20261005T061500Z\nRRULE:FREQ=WEEKLY;BYDAY=XX",
        "SUMMARY:No step\nDTSTART:20261005T061500Z\nRRULE:FREQ=DAILY;INTERVAL=0",
        "SUMMARY:No period\nDTSTART:20261005T061500Z\nRRULE:COUNT=3",
        "SUMMARY:Often\nDTSTART:20261005T061500Z\nRRULE:FREQ=DAILY;BYMINUTE=0,1,2",
        good,
    )
    assert [title for title, *_ in local(content)] == ["Good"]


def test_a_broken_time_zone_is_a_broken_file() -> None:
    zone = (
        b"BEGIN:VTIMEZONE\nTZID:Odd\nBEGIN:STANDARD\nDTSTART:19701025T030000\nTZOFFSETFROM:+0200\n"
        b"TZOFFSETTO:+0100\nRRULE:BYMONTH=10\nEND:STANDARD\nEND:VTIMEZONE\n"
    )
    content = calendar("SUMMARY:Lab\nDTSTART;TZID=Odd:20261005T061500\nDURATION:PT1H")
    with pytest.raises(CalendarError) as caught:
        read_calendar(content.replace(b"BEGIN:VEVENT", zone + b"BEGIN:VEVENT"), NOW)
    assert caught.value.problem == "file"


def test_an_old_series_is_read_quickly() -> None:
    content = calendar("SUMMARY:Pill\nDTSTART:19500101T061500Z\nDURATION:PT1H\nRRULE:FREQ=DAILY")
    started = time.perf_counter()
    assert len(read_calendar(content, NOW)) > 300
    assert time.perf_counter() - started < 5


def test_too_many_repetitions_are_refused_before_all_are_counted(monkeypatch) -> None:
    content = calendar(*["DTSTART:20261005T061500Z\nDURATION:PT1H\nRRULE:FREQ=DAILY"] * 1000)
    counted = []
    one_event = ics._event
    monkeypatch.setattr(ics, "_event", lambda part: counted.append(1) or one_event(part))
    with pytest.raises(CalendarError) as caught:
        read_calendar(content, NOW)
    assert caught.value.problem == "size"
    assert len(counted) < 6_000


def test_a_calendar_that_takes_too_long_is_refused(monkeypatch) -> None:
    monkeypatch.setattr(ics, "_MOST_SECONDS", -1)
    with pytest.raises(CalendarError) as caught:
        read_calendar(calendar("DTSTART:20261005T061500Z"), NOW)
    assert caught.value.problem == "size"


def test_a_file_with_nothing_but_mistakes_is_no_empty_calendar() -> None:
    with pytest.raises(CalendarError) as caught:
        read_calendar(calendar("SUMMARY:No start", "DTSTART:2026-10-05"), NOW)
    assert caught.value.problem == "file"
    assert read_calendar(calendar(), NOW) == [], "but a calendar can be empty"


def test_long_and_strange_titles_are_one_short_line() -> None:
    content = calendar(f"SUMMARY:{'A' * 500}\nDTSTART:20261005T061500Z", "DTSTART:20261006T061500Z")
    assert [len(title) for title, *_ in local(content)] == [200, 1]
    (one,) = read_calendar(calendar("SUMMARY:Two\\nlines\nDTSTART:20261005T061500Z"), NOW)
    assert one.title == "Two lines"


@pytest.mark.parametrize("content", [b"", b"<html>Sign in</html>", bytes(range(256)), b"\xff" * 99])
def test_other_files_are_refused(content: bytes) -> None:
    with pytest.raises(CalendarError) as error:
        read_calendar(content, NOW)
    assert error.value.problem == "file"


def test_too_much_is_refused(monkeypatch) -> None:
    every_day = calendar("SUMMARY:A\nDTSTART:20261005T061500Z\nRRULE:FREQ=DAILY")
    monkeypatch.setattr(ics, "_MOST_EVENTS", 100)
    with pytest.raises(CalendarError, match="too large"):
        read_calendar(every_day, NOW)
    monkeypatch.setattr(ics, "_MOST_BYTES", 10)
    with pytest.raises(CalendarError, match="too large"):
        read_calendar(every_day, NOW)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="x" * 99))
    )
    with pytest.raises(CalendarError, match="too large"):
        download(client, SECRET)


@pytest.mark.parametrize("status", [403, 404, 500])
def test_a_failed_download_does_not_name_the_address(status: int) -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status)))
    with pytest.raises(CalendarError) as error:
        download(client, SECRET)
    assert error.value.problem == "connection"
    assert "calendar.example.com" not in str(error.value)
    assert error.value.__context__ is None, "a traceback would show the address"


def test_the_calendar_is_only_asked_for_safely() -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200, content=b"calendar")

    client = httpx.Client(transport=httpx.MockTransport(answer))
    assert download(client, SECRET.replace("https", "webcal")) == b"calendar"
    assert asked == [SECRET]
    for address in (SECRET.replace("https", "http"), "file:///C:/private/agent.db", ""):
        with pytest.raises(CalendarError):
            download(client, address)
    assert asked == [SECRET]


def test_a_redirect_must_be_safe_as_well() -> None:
    ways = {
        SECRET: "https://calendar.example.com/new",
        "https://calendar.example.com/new": "http://calendar.example.com/private-0123456789",
        "https://calendar.example.com/round": "https://calendar.example.com/round",
    }
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(302, headers={"Location": ways[asked[-1]]})

    client = httpx.Client(transport=httpx.MockTransport(answer), follow_redirects=True)
    with pytest.raises(CalendarError) as caught:
        download(client, SECRET)
    assert caught.value.problem == "address"
    assert asked == [SECRET, "https://calendar.example.com/new"], "never asked without encryption"
    with pytest.raises(CalendarError) as caught:
        download(client, "https://calendar.example.com/round")
    assert caught.value.problem == "connection"


INTERVIEW = Interview(
    7, 1, "Python Intern", "Acme, Sp. z o.o.",
    datetime(2026, 10, 5, 8, 0, tzinfo=UTC), datetime(2026, 10, 5, 9, 0, tzinfo=UTC),
    "Prosta 20, Warszawa; 4th floor",
)  # fmt: skip


def test_interviews_survive_the_way_to_another_calendar() -> None:
    content = write_calendar([INTERVIEW], NOW, "InternOS")
    (back,) = read_calendar(content, NOW)
    assert (back.start, back.end) == (INTERVIEW.start, INTERVIEW.end)
    assert back.title == "Python Intern, Acme, Sp. z o.o."
    assert back.place == INTERVIEW.place
    event = icalendar.Calendar.from_ical(content).walk("VEVENT")[0]
    assert event["UID"] == "interview-7@internship-agent"
    assert [str(alarm["TRIGGER"].to_ical(), "ascii") for alarm in event.walk("VALARM")] == [
        "-P1D", "-PT2H",
    ]  # fmt: skip


def test_the_link_to_google_fills_in_the_form() -> None:
    url = httpx.URL(google_link(INTERVIEW))
    assert (url.scheme, url.host) == ("https", "calendar.google.com")
    assert url.params["dates"] == "20261005T080000Z/20261005T090000Z"
    assert url.params["text"] == "Python Intern, Acme, Sp. z o.o."
    assert url.params["location"] == INTERVIEW.place
