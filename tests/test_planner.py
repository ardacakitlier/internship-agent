"""The calendar in Telegram, on the command line, and in the daily run."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from internship_agent import app as app_module
from internship_agent import cli, discovery, planner
from internship_agent.agenda import WARSAW, CalendarEvent
from internship_agent.app import App, build_drafts
from internship_agent.bot import Bot
from internship_agent.models import Decision
from internship_agent.pipeline import SearchResult
from internship_agent.profile import Profile
from internship_agent.settings import SettingsError
from internship_agent.store import LINKED_CALENDAR, Store
from internship_agent.telegram import Event, TelegramError
from test_bot import Chat

# A Monday, with classes until 14:00 in the profile.
NOW = datetime(2027, 1, 11, 7, 0, tzinfo=WARSAW)
TIMETABLE = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:test
BEGIN:VEVENT
UID:1
DTSTAMP:20260901T000000Z
SUMMARY:Databases
DTSTART;TZID=Europe/Warsaw:20270113T101500
DTEND;TZID=Europe/Warsaw:20270113T114500
RRULE:FREQ=WEEKLY;COUNT=10
END:VEVENT
END:VCALENDAR
"""


@pytest.fixture
def clock(monkeypatch) -> type:
    class Clock(datetime):
        moment = NOW

        @classmethod
        def now(cls, tz=None) -> datetime:
            return cls.moment.astimezone(tz)

    monkeypatch.setattr(planner, "datetime", Clock)
    return Clock


@pytest.fixture
def world(store, profile, cvs, make_job, clock):
    class World:
        chat = Chat()

        def __init__(self) -> None:
            self.store = store
            self.bot = Bot(self.chat, store, profile, None, None, cvs, lambda: None, "08:00")

        def applied(self, number: int = 1, **changes) -> int:
            store.add_job(make_job(url=f"https://example.com/{number}", **changes))
            job_id = store.jobs("new")[0].id
            store.mark_applied(job_id, "sent")
            return job_id

        def press(self, action: str) -> None:
            self.bot.handle(Event(len(self.chat.messages), action=action))

        def reply(self, text: str, to: int | None = None) -> None:
            self.bot.handle(Event(999, text=text, reply_to=to or len(self.chat.messages)))

        def command(self, text: str) -> None:
            self.bot.handle(Event(999, text=text))

    return World()


def kinds(store: Store) -> list[str]:
    rows = store._db.execute("SELECT kind FROM events ORDER BY id")
    return [row["kind"] for row in rows]


def test_from_the_button_to_the_calendar(world) -> None:
    job_id = world.applied(title="Data <Intern>")
    world.press(f"interview:{job_id}")
    assert "When is the interview?" in world.chat.last
    assert "Data &lt;Intern&gt;" in world.chat.last
    world.reply("13.01 15:30-16:15 Google <Meet>")
    for part in ("Wednesday, 13 January 2027, 15:30–16:15", "Google &lt;Meet&gt;"):
        assert part in world.chat.last
    assert "At the same time" not in world.chat.last
    google, cancel = (button for row in world.chat.messages[-1][1] for button in row)
    assert google.url.startswith("https://calendar.google.com/")
    assert cancel.action == f"unplan:{job_id}"
    (planned,) = world.store.interviews()
    assert planned.start == datetime(2027, 1, 13, 14, 30, tzinfo=UTC)
    assert kinds(world.store)[-2:] == ["interview", "planned"]


def test_a_clash_is_said_at_once(world) -> None:
    world.store.save_calendar(
        "uni",
        [CalendarEvent("Exam <1>", datetime(2027, 1, 13, 9, tzinfo=UTC),
                       datetime(2027, 1, 13, 10, tzinfo=UTC))],
    )  # fmt: skip
    first, second = world.applied(1), world.applied(2, title="Java Intern")
    world.press(f"interview:{first}")
    world.reply("13.01 10:30")
    assert "At the same time: 10:00–11:00 Exam &lt;1&gt;" in world.chat.last
    world.press(f"interview:{second}")
    world.reply("13.01 11:00")
    assert "At the same time: 10:30–11:30 Python Intern" in world.chat.last
    assert "Exam" not in world.chat.last, "it ends when the interview begins"


def test_a_class_without_a_name_is_still_called_something(world, profile) -> None:
    unnamed = {"weekly_busy": {"mon": ["08:00-14:00"]}}
    world.bot = Bot(
        world.chat, world.store, Profile.model_validate(profile.model_dump() | unnamed),
        None, None, world.bot._cvs, lambda: None, "08:00",
    )  # fmt: skip
    world.command("/calendar")
    assert "08:00–14:00 class" in world.chat.messages[-1][0]


def test_a_mistake_is_asked_about_and_can_be_corrected(world) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("soon")
    assert "could not read this time" in world.chat.last
    assert world.store.interviews() == []
    world.reply("10.01 10:00")
    assert "in the past" in world.chat.last
    world.reply("14.01 10:00")
    assert "Thursday, 14 January 2027, 10:00–11:00" in world.chat.last


def test_an_interview_is_moved_and_not_doubled(world) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    question = len(world.chat.messages)
    world.reply("14.01 10:00")
    (first,) = world.store.interviews()
    world.reply("15.01 12:00")
    (moved,) = world.store.interviews()
    assert (moved.id, moved.start.day) == (first.id, 15)
    world.reply("16.01 12:00", to=question)
    assert [one.start.day for one in world.store.interviews()] == [16], "an old message works too"
    world.press(f"plan:{job_id}")
    assert "16 January 2027" in world.chat.last


def test_a_second_round_keeps_the_first(world, clock) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("12.01 10:00")
    clock.moment = NOW + timedelta(days=3)
    world.press(f"plan:{job_id}")
    assert "When is the interview?" in world.chat.last
    world.reply("20.01 10:00")
    assert [one.start.day for one in world.store.interviews()] == [12, 20]


def test_messages_of_the_first_round_do_not_touch_the_second(world, clock) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    question = len(world.chat.messages)
    world.reply("12.01 10:00")
    shown = len(world.chat.messages)
    clock.moment = NOW + timedelta(days=3)
    world.press(f"plan:{job_id}")
    world.reply("20.01 10:00")
    for message in (question, shown):
        world.reply("21.01 09:00", to=message)
        assert "20 January 2027" in world.chat.last, "it shows the one that can be moved"
    world.bot.handle(Event(shown, action=f"unplan:{job_id}"))
    assert "already handled" in world.chat.last
    assert [one.start.day for one in world.store.interviews()] == [12, 20]


def test_a_second_round_without_a_time_is_not_forgotten(world, clock) -> None:
    def waiting() -> list[int]:
        return [job.id for job in world.store.interviews_without_time()]

    job_id = world.applied()
    world.press(f"interview:{job_id}")
    assert waiting() == [job_id]
    world.reply("12.01 10:00")
    clock.moment = NOW + timedelta(days=3)
    assert waiting() == [], "the first one is over, and nobody spoke of another"
    world.press(f"interview:{job_id}")
    assert waiting() == [job_id]
    world.reply("20.01 10:00")
    assert waiting() == []
    world.press(f"unplan:{job_id}")
    assert waiting() == [job_id]


def test_the_number_of_an_interview_is_never_used_again(world) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("14.01 10:00")
    (first,) = world.store.interviews()
    world.press(f"unplan:{job_id}")
    world.press(f"plan:{job_id}")
    world.reply("15.01 10:00")
    (second,) = world.store.interviews()
    assert second.id != first.id, "another calendar would take it for the same"


def test_an_interview_can_be_taken_out(world) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("14.01 10:00")
    world.press(f"unplan:{job_id}")
    assert "took the interview out" in world.chat.last
    assert (world.store.interviews(), world.store.job(job_id).stage) == ([], "interview")
    assert kinds(world.store)[-1] == "unplanned"
    world.press(f"unplan:{job_id}")
    assert "already handled" in world.chat.last


@pytest.mark.parametrize("button", ["rejection", "joboffer", "waiting"])
def test_no_interview_is_left_when_the_application_went_on(world, button) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    question = len(world.chat.messages)
    world.reply("14.01 10:00")
    world.press(f"{button}:{job_id}")
    assert world.store.interviews() == []
    world.reply("15.01 10:00", to=question)
    assert "already handled" in world.chat.last
    assert world.store.interviews() == []


def test_a_reply_to_something_else_is_not_a_time(world) -> None:
    world.reply("14.01 10:00", to=500)
    assert "I look for internships" in world.chat.last
    assert world.store.interviews() == []


def test_the_next_days(world) -> None:
    for number, text in ((1, "12.01 16:00"), (2, "13.01 11:00-12:00 Prosta 20")):
        job_id = world.applied(number, title=f"Intern {number}")
        world.press(f"interview:{job_id}")
        world.reply(text)
    waiting = world.applied(3, title="Intern 3")
    world.press(f"interview:{waiting}")
    events = [
        ("Databases", 13, 10, 12, False), ("Holiday", 15, 0, 23, True), ("Run", 16, 9, 10, False),
        ("Last week", 5, 9, 10, False), ("Next month", 28, 9, 10, False),
    ]  # fmt: skip
    world.store.save_calendar(
        "uni",
        [
            CalendarEvent(title, *(datetime(2027, 1, day, hour, tzinfo=WARSAW).astimezone(UTC)
                                   for hour in hours), is_all_day=all_day, is_busy=not all_day)
            for title, day, *hours, all_day in events
        ],
    )  # fmt: skip
    world.command("/calendar")
    days = world.chat.last.split("\n\n")[1:]
    assert days[0] == "<b>Monday, 11 January</b>\n• 08:00–14:00 classes\nFree: 14:00–18:00"
    assert days[1].splitlines()[1:] == [
        "• 08:00–18:00 classes", "🗓 16:00–17:00 Intern 1",
        "⚠️ At the same time: 08:00–18:00 classes",
    ]  # fmt: skip
    assert days[2].splitlines()[1:] == [
        "• 10:00–12:00 Databases", "🗓 11:00–12:00 Intern 2 (Prosta 20)",
        "⚠️ At the same time: 10:00–12:00 Databases", "Free: 08:00–10:00, 12:00–18:00",
    ]  # fmt: skip
    assert days[4].splitlines()[1:] == ["• Holiday", "Free: 08:00–18:00"]
    assert days[5].splitlines()[1:] == ["• 09:00–10:00 Run"], "no working hours at the weekend"
    assert len(days) == 6, "an empty Sunday says nothing"
    assert world.chat.actions() == [f"plan:{waiting}"]


def test_a_very_full_week_fits_into_messages(world) -> None:
    start = datetime(2027, 1, 13, 7, tzinfo=UTC)
    world.store.save_calendar(
        "full",
        [CalendarEvent("&" * 200, start + timedelta(days=day, minutes=number),
                       start + timedelta(days=day, minutes=number + 1))
         for day in range(3) for number in range(8)],
    )  # fmt: skip
    world.command("/takvim")
    sent = [text for text, _ in world.chat.messages]
    assert len(sent) > 1
    assert all(len(text) <= 4096 for text in sent)


def test_reminders_come_a_day_and_two_hours_before(world, clock) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("14.01 10:00 Prosta 20")
    world.chat.messages.clear()

    def after(**time) -> list[str]:
        clock.moment = NOW + timedelta(**time)
        world.chat.messages.clear()
        world.bot.planner.remind(clock.moment)
        world.bot.planner.remind(clock.moment + timedelta(seconds=30))
        return [text.splitlines()[0] for text, _ in world.chat.messages]

    assert after(days=2) == []
    assert after(days=2, hours=3) == ["⏰ Your interview is in 24 h"]
    assert after(days=2, hours=10) == []
    assert after(days=3, hours=1, minutes=20) == ["⏰ Your interview is in 1 h 40 min"]
    assert after(days=3, hours=2) == []
    assert after(days=3, hours=4) == []


def test_no_reminder_right_after_the_time_was_entered(world) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("bugün 08:30")
    world.chat.messages.clear()
    world.bot.planner.remind(NOW + timedelta(minutes=5))
    assert world.chat.messages == []


def test_a_reminder_that_telegram_refuses_comes_later(world, monkeypatch) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("13.01 10:00")
    due = NOW + timedelta(days=2)
    send = world.chat.send

    def refuse(*_: object) -> int:
        raise TelegramError("sendMessage failed")

    monkeypatch.setattr(world.chat, "send", refuse)
    world.bot.planner.remind(due)  # nothing is raised, so the buttons keep working
    monkeypatch.setattr(world.chat, "send", send)
    world.bot.planner.remind(due)
    assert "⏰ Your interview is in 3 h" in world.chat.last


def test_a_time_that_telegram_did_not_confirm_is_still_reminded_of(world, monkeypatch) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    send = world.chat.send

    def refuse(*_: object) -> int:
        raise TelegramError("sendMessage failed")

    monkeypatch.setattr(world.chat, "send", refuse)
    with pytest.raises(TelegramError):
        world.reply("bugün 08:30")
    monkeypatch.setattr(world.chat, "send", send)
    world.bot.planner.remind(NOW + timedelta(minutes=1))
    assert "⏰ Your interview is in 1 h 29 min" in world.chat.last


def test_one_refused_reminder_does_not_hold_back_the_others(world, monkeypatch) -> None:
    for number, title in enumerate(["Backend Intern", "Data Intern"], 1):
        world.press(f"interview:{world.applied(number, title=title, company=title)}")
        world.reply(f"13.01 1{number}:00")
    world.chat.messages.clear()
    send = world.chat.send

    def refuse(text: str, *more: object) -> int:
        if "Backend" in text.splitlines()[1]:
            raise TelegramError("sendMessage failed")
        return send(text, *more)

    monkeypatch.setattr(world.chat, "send", refuse)
    world.bot.planner.remind(NOW + timedelta(days=2))
    assert ["Data Intern" in text for text, _ in world.chat.messages] == [True]


def test_a_reminder_with_many_clashes_fits_into_a_message(world) -> None:
    start = datetime(2027, 1, 14, 9, tzinfo=UTC)
    world.store.save_calendar(
        "full", [CalendarEvent("&" * 200, start, start + timedelta(hours=1))] * 30
    )
    world.press(f"interview:{world.applied()}")
    world.reply("14.01 10:00")
    assert len(world.chat.last) < 4096
    assert "… +25" in world.chat.last


# --- The linked calendar ---

ADDRESS = "https://calendar.example.com/private-0123456789/basic.ics"


@pytest.fixture
def linked(tmp_path: Path, monkeypatch, make_settings, profile, store, cv):
    class Linked:
        answer = httpx.Response(200, content=TIMETABLE)
        chat = Chat()

        def app(self, address: str = ADDRESS) -> App:
            settings = make_settings(CALENDAR_ICS_URL=address)
            transport = httpx.MockTransport(lambda _: self.answer)
            client, drafts = httpx.Client(transport=transport), build_drafts(settings)
            return App(settings, profile, client, store, self.chat, cv, drafts)

    monkeypatch.setattr(app_module, "build_sources", lambda *_: [])
    return Linked()


def test_a_broken_link_is_told_once_and_the_copy_stays(linked, store, caplog) -> None:
    app = linked.app()
    app.read_linked_calendar()
    events = store.calendar_events()
    linked.answer = httpx.Response(404)
    app.read_linked_calendar()
    app.read_linked_calendar()
    assert store.calendar_events() == events
    assert len(linked.chat.messages) == 1
    assert "no connection" in linked.chat.last
    for text in (linked.chat.last, caplog.text):
        assert "example.com" not in text
        assert "0123456789" not in text
    linked.answer = httpx.Response(200, content=TIMETABLE)
    app.read_linked_calendar()
    linked.answer = httpx.Response(500)
    app.read_linked_calendar()
    assert len(linked.chat.messages) == 2, "a new problem is told again"
    app.close()


def test_a_link_that_was_taken_out_leaves_nothing(linked, store) -> None:
    app = linked.app()
    app.read_linked_calendar()
    app.close()
    store.save_calendar("uni", store.calendar_events())
    app = linked.app(address="")
    app.read_linked_calendar()
    assert [calendar.name for calendar in store.calendars()] == ["uni"]
    app.close()


def test_a_calendar_full_of_mistakes_does_not_replace_the_copy(linked, store) -> None:
    app = linked.app()
    app.read_linked_calendar()
    events = store.calendar_events()
    broken = TIMETABLE.replace(b"20270113T101500", b"tomorrow")
    linked.answer = httpx.Response(200, content=broken)
    app.read_linked_calendar()
    assert events and store.calendar_events() == events
    app.close()


def test_a_link_that_was_taken_out_is_in_no_reminder(linked, store, make_job, monkeypatch) -> None:
    start = datetime.now(UTC) + timedelta(hours=1)
    store.add_job(make_job())
    store.mark_applied(1, "sent")
    store.set_stage(1, "interview", 1)
    now = start - timedelta(days=2)
    assert store.plan_interview(1, start, start + timedelta(hours=1), "", now)
    secret = CalendarEvent("Doctor", start, start + timedelta(hours=1))
    store.save_calendar(LINKED_CALENDAR, [secret])
    store.set_meta("last_run", datetime.now(WARSAW).date().isoformat())
    app = linked.app(address="")

    def stop(_: int) -> list[Event]:
        raise KeyboardInterrupt

    monkeypatch.setattr(linked.chat, "events", stop, raising=False)
    with pytest.raises(KeyboardInterrupt):
        app_module.serve(app, linked.chat, "00:00")
    assert "⏰" in linked.chat.last
    assert "Doctor" not in linked.chat.last


@pytest.mark.parametrize("address", ["http://calendar.example.com/secret", "C:/secret.ics"])
def test_an_unsafe_address_is_refused_without_being_shown(make_settings, address) -> None:
    with pytest.raises(SettingsError) as error:
        make_settings(CALENDAR_ICS_URL=address)
    assert "secret" not in str(error.value)


def test_listings_are_judged_with_the_imported_timetable(
    linked, tmp_path: Path, monkeypatch, profile
) -> None:
    app = linked.app()
    seen = []

    def search(_sources, _store, person, *_: object) -> SearchResult:
        seen.append(person)
        return SearchResult()

    monkeypatch.setattr(discovery, "search", search)
    monkeypatch.setattr(app.discovery.transit, "prepare", lambda _: None)
    app.search()
    start = datetime.now(UTC).replace(hour=9, minute=0, second=0, microsecond=0)
    app._ledger.save_calendar(
        "uni",
        [CalendarEvent("Lab", start + timedelta(days=day), start + timedelta(days=day, hours=1))
         for day in range(28)],
    )  # fmt: skip
    app.search()
    assert seen[0] is profile
    assert "wed" in seen[1].weekly_busy
    app.close()


# --- The command line ---


def run(monkeypatch, home: Path, *args: str) -> None:
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(home))
    monkeypatch.setattr(sys, "argv", ["internship-agent", "calendar", *args])
    cli.main()


def test_a_file_is_imported_listed_and_removed(tmp_path: Path, monkeypatch, capsys) -> None:
    now = datetime.now(WARSAW).replace(hour=10, minute=0, second=0, microsecond=0)
    file = tmp_path / "timetable.ics"
    file.write_bytes(TIMETABLE.replace(b"20270113T10", f"{now:%Y%m%dT10}".encode())
                     .replace(b"20270113T11", f"{now:%Y%m%dT11}".encode()))  # fmt: skip
    for _ in range(2):
        run(monkeypatch, tmp_path, "import", str(file))
        assert "timetable: 10 etkinlik" in capsys.readouterr().out
    run(monkeypatch, tmp_path, "list")
    assert capsys.readouterr().out.count("timetable: 10") == 1, "not imported twice"
    run(monkeypatch, tmp_path, "remove", "timetable")
    capsys.readouterr()
    run(monkeypatch, tmp_path, "list")
    assert "No calendars" in capsys.readouterr().out
    assert file.exists()


def test_mistakes_are_explained(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "page.ics").write_text("<html>", encoding="utf-8")
    (tmp_path / f"{LINKED_CALENDAR}.ics").write_bytes(TIMETABLE)
    for args, words in [
        (("import",), "file name is needed"),
        (("import", str(tmp_path / "none.ics")), "not found"),
        (("import", str(tmp_path / "page.ics")), "not a calendar file"),
        (("import", str(tmp_path / f"{LINKED_CALENDAR}.ics")), "another file name"),
        (("remove", "none"), "no such calendar"),
        (("export", str(tmp_path / "new.ics")), "no interview"),
    ]:
        with pytest.raises(SystemExit, match=words):
            run(monkeypatch, tmp_path, *args)
    assert not (tmp_path / "private").exists(), "a mistake leaves no database behind"


def test_interviews_are_exported_and_nothing_is_overwritten(
    tmp_path: Path, monkeypatch, make_job, capsys
) -> None:
    (tmp_path / "private").mkdir()
    store = Store(tmp_path / "private" / "agent.db")
    store.add_job(make_job())
    store.mark_applied(1, "sent")
    store.set_stage(1, "interview", 1)
    now = datetime.now(UTC)
    store.plan_interview(1, now + timedelta(days=1), now + timedelta(days=1, hours=1), "", now)
    store.close()
    file = tmp_path / "interviews.ics"
    run(monkeypatch, tmp_path, "export", str(file))
    assert b"SUMMARY:Python Intern" in file.read_bytes()
    with pytest.raises(SystemExit, match="already exists"):
        run(monkeypatch, tmp_path, "export", str(file))


def test_it_says_when_to_leave_for_the_office(world, clock, make_assessment) -> None:
    job_id = world.applied()
    facts = make_assessment(office_address="ul. Prosta 20, Warszawa")
    decision = Decision(keep=True, score=80, commute_minutes=25, commute_is_exact=True)
    world.store.save_evaluation(job_id, facts, decision)
    world.press(f"interview:{job_id}")
    world.reply("13.01 15:30 Prosta 20")
    assert "About 25 min from home. Leave at 14:55" in world.chat.last
    clock.moment = datetime(2027, 1, 13, 13, 45, tzinfo=WARSAW)
    world.bot.planner.remind(clock.moment)
    assert "Leave at 14:55" in world.chat.last
    world.reply("13.01 15:30 Google Meet")
    assert "Leave at" not in world.chat.last


@pytest.mark.parametrize(
    "text",
    ["tomorrow 2:30 PM Meet", "tomorrow 15:00-17 Meet", "tomorrow 14:30 UTC",
     "yarın 12:00-13:5 Zoom"],
)  # fmt: skip
def test_an_unclear_time_is_not_saved_and_reminds_of_nothing(world, text: str) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply(text)
    assert world.store.interviews() == []
    assert "24-hour clock" in world.chat.last and "Warsaw" in world.chat.last
    assert "<code>14.01 15:30-16:30 Google Meet</code>" in world.chat.last
    count = len(world.chat.messages)
    for hours in range(48):
        world.bot.planner.remind(NOW + timedelta(hours=hours))
    assert len(world.chat.messages) == count
    world.reply("tomorrow 14:30-15:30 Meet")
    assert "Tuesday, 12 January 2027, 14:30–15:30" in world.chat.last


def test_an_unclear_time_does_not_move_an_interview(world) -> None:
    job_id = world.applied()
    world.press(f"interview:{job_id}")
    world.reply("14.01 10:00 Prosta 20")
    before = world.store.interviews()
    world.reply("15.01 2:30 PM Prosta 20")
    assert world.store.interviews() == before
    world.reply("15.01 14:30 Prosta 20")
    (moved,) = world.store.interviews()
    assert (moved.id, moved.start) == (before[0].id, datetime(2027, 1, 15, 13, 30, tzinfo=UTC))
