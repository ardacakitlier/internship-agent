"""The daily run on a pretend computer: late, asleep, without internet, killed, started twice."""

import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
import yaml

from internship_agent import cli, daily, discovery, web
from internship_agent.agenda import WARSAW, overdue_since
from internship_agent.daily import is_due, make_step, run_today
from internship_agent.locks import only_one
from internship_agent.models import SearchProgress
from internship_agent.settings import load_settings
from internship_agent.sources import SourceError
from internship_agent.store import Store
from internship_agent.telegram import TelegramError
from internship_agent.web import OnlyReading, OnlyTelling, telling_client
from tests_support import BOT_TOKEN, OWNER

SRC = Path(__file__).parents[1] / "src"
WAKE_UP = timedelta(minutes=30)  # how often Windows starts it
EIGHT = datetime(2026, 12, 28, 8, 0, tzinfo=WARSAW)  # a Monday


class Listings:
    name = "Example Jobs"

    def __init__(self) -> None:
        self.jobs: list = []
        self.asked = 0

    def fetch(self, wanted):
        self.asked += 1
        if not Computer.has_internet:
            raise SourceError("no network")
        return [job for job in self.jobs if wanted(job)]


class Computer:
    """Its home folder, its internet, and what reached the student."""

    has_internet = True

    def __init__(self, home: Path) -> None:
        self.home = home
        self.listings = Listings()
        self.telegram_works = True
        self.sent: list[dict] = []
        self.asked_for: list[str] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.asked_for.append(f"{request.method} {host}")
        if not self.has_internet:
            raise httpx.ConnectError("no network")
        if host != "api.telegram.org":
            return httpx.Response(503)  # no timetable today
        assert request.url.path == f"/bot{BOT_TOKEN}/sendMessage"
        if not self.telegram_works:
            return httpx.Response(502, text="bad gateway")
        self.sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(self.sent)}})

    def start(self, now: datetime) -> str:
        """What Windows does. Every start is a new program that opens everything again."""
        return make_step(load_settings(self.home), now)

    def run(self, begin: datetime, end: datetime, zone: tzinfo = UTC) -> list[datetime]:
        """Switched on from `begin` to `end`. Returns when a source was asked, in Poland.

        `zone` is what the computer's own clock is set to.
        """
        moment, searches = begin.astimezone(UTC), []
        while moment < end.astimezone(UTC):
            before = self.listings.asked
            self.start(moment.astimezone(zone))
            if self.listings.asked > before:
                searches.append(moment.astimezone(WARSAW))
            moment += WAKE_UP
        return searches

    @property
    def said(self) -> str:
        return "\n".join(message["text"] for message in self.sent)

    def store(self) -> closing[Store]:
        return closing(Store(load_settings(self.home).database))


@pytest.fixture
def computer(tmp_path: Path, monkeypatch, profile, make_job) -> Computer:
    for name in ("SEND_EMAILS", "RUN_AT", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "private").mkdir()
    text = yaml.safe_dump(profile.model_dump(mode="json"), allow_unicode=True)
    (tmp_path / "private" / "profile.yaml").write_text(text, encoding="utf-8")
    keys = f"TELEGRAM_BOT_TOKEN={BOT_TOKEN}\nTELEGRAM_CHAT_ID={OWNER}\n"
    (tmp_path / ".env").write_text(keys, encoding="utf-8")
    monkeypatch.setattr(Computer, "has_internet", True)
    it = Computer(tmp_path)
    it.listings.jobs = [make_job()]
    transport = httpx.MockTransport(it.answer)
    # Below the real clients, so that what they refuse is refused here too.
    monkeypatch.setattr(web, "http_client", lambda: httpx.Client(transport=transport))
    monkeypatch.setattr(daily, "build_sources", lambda *_: [it.listings])
    return it


def day(number: int, clock: str = "08:00") -> datetime:
    return datetime.fromisoformat(f"2026-12-{number}T{clock}").replace(tzinfo=WARSAW)


# --- When ---


def test_on_time(computer) -> None:
    assert computer.start(EIGHT - timedelta(minutes=1)) == "nothing"
    assert computer.listings.asked == 0 and computer.asked_for == []
    assert computer.start(EIGHT) == "told"
    (message,) = computer.sent
    assert message["chat_id"] == str(OWNER)


@pytest.mark.parametrize("clock", ["08:01", "13:20", "23:59"])
def test_switched_on_late(computer, clock: str) -> None:
    """Off, or asleep, at eight: the search is made up for, once."""
    assert computer.start(day(28, clock)) == "told"
    assert computer.start(day(28, clock) + timedelta(seconds=30)) == "nothing"
    assert (computer.listings.asked, len(computer.sent)) == (1, 1)


def test_days_that_were_slept_through_are_not_made_up_for(computer) -> None:
    assert computer.run(day(20), day(20, "09:00")) == [day(20)]
    assert computer.run(day(28, "11:10"), day(28, "20:00")) == [day(28, "11:10")]


def test_the_same_day_again_and_again(computer) -> None:
    """Restarts, sign-ins and the start every half hour."""
    assert computer.run(day(28, "00:00"), day(29, "00:00")) == [EIGHT]
    assert len(computer.sent) == 1


def test_without_a_daily_search(computer, monkeypatch) -> None:
    monkeypatch.setenv("RUN_AT", "off")
    assert computer.run(day(28, "00:00"), day(29, "00:00")) == []
    assert computer.sent == []


@pytest.mark.parametrize(
    ("moment", "last_run", "expected"),
    [
        # In winter, eight in Poland is 7:00 UTC, and in summer 6:00 UTC.
        ("2026-12-28T06:59Z", None, False),
        ("2026-12-28T07:00Z", None, True),
        ("2026-12-28T07:00Z", "2026-12-27", True),
        ("2026-12-28T07:00Z", "2026-12-28", False),
        ("2027-06-28T05:59Z", None, False),
        ("2027-06-28T06:00Z", None, True),
        # The Sundays on which the clocks change.
        ("2027-03-27T06:59Z", None, False),
        ("2027-03-28T06:00Z", "2027-03-27", True),
        ("2027-10-30T05:59Z", None, False),
        ("2027-10-31T06:59Z", "2027-10-30", False),
        ("2027-10-31T07:00Z", "2027-10-30", True),
        # A computer that is set to another part of the world.
        ("2026-12-28T16:00+09:00", None, True),
        ("2026-12-28T15:59+09:00", None, False),
        ("2026-12-29T01:00+09:00", "2026-12-28", False),  # still the 28th in Poland
        ("2026-12-28T02:00-05:00", None, True),
        ("2026-12-27T20:00-05:00", "2026-12-27", False),  # the 28th in Poland, but at night
        # A last day in the future, from a clock that was wrong.
        ("2026-12-28T07:00Z", "2031-01-01", True),
    ],
)
def test_the_day_and_the_hour_are_those_of_poland(moment, last_run, expected) -> None:
    now = datetime.fromisoformat(moment)
    assert is_due(now, "08:00", last_run) is expected
    assert is_due(now, None, last_run) is False


def test_a_computer_on_which_it_is_already_tomorrow(computer) -> None:
    """At 1:00 in Tokyo, it is 17:00 of the day before in Poland, and that day counts."""
    tokyo = ZoneInfo("Asia/Tokyo")
    assert computer.start(datetime(2026, 12, 29, 1, 0, tzinfo=tokyo)) == "told"
    assert "28.12.2026" in computer.sent[0]["text"]
    assert computer.start(datetime(2026, 12, 29, 15, 59, tzinfo=tokyo)) == "nothing"
    assert computer.start(datetime(2026, 12, 29, 16, 0, tzinfo=tokyo)) == "told"
    assert "29.12.2026" in computer.sent[1]["text"]


@pytest.mark.parametrize(
    ("first", "last"),
    [(date(2027, 3, 26), date(2027, 3, 30)), (date(2027, 10, 29), date(2027, 11, 2))],
)
@pytest.mark.parametrize("zone", ["Europe/Warsaw", "Asia/Tokyo", "America/New_York"])
def test_one_search_a_day_while_the_clocks_change(computer, first, last, zone) -> None:
    begin = datetime(first.year, first.month, first.day, tzinfo=WARSAW)
    end = datetime(last.year, last.month, last.day, 23, tzinfo=WARSAW)
    searches = computer.run(begin, end, ZoneInfo(zone))
    days = [first + timedelta(days=number) for number in range((last - first).days + 1)]
    assert [moment.date() for moment in searches] == days
    assert {f"{moment:%H:%M}" for moment in searches} == {"08:00"}


def test_an_hour_that_is_skipped_or_comes_twice(computer, monkeypatch) -> None:
    monkeypatch.setenv("RUN_AT", "02:30")
    for first in (datetime(2027, 3, 28, tzinfo=WARSAW), datetime(2027, 10, 31, tzinfo=WARSAW)):
        assert len(computer.run(first, first + timedelta(hours=22))) == 1


# --- Without internet ---


def test_a_short_break_of_the_internet(computer, monkeypatch) -> None:
    monkeypatch.setattr(Computer, "has_internet", False)
    assert computer.start(EIGHT) == "offline"
    assert computer.start(EIGHT + timedelta(minutes=1)) == "nothing", "not again at once"
    monkeypatch.setattr(Computer, "has_internet", True)
    assert computer.start(EIGHT + timedelta(minutes=29)) == "nothing"
    assert computer.start(EIGHT + timedelta(minutes=30)) == "told"
    assert computer.listings.asked == 2 and len(computer.sent) == 1


def test_a_whole_day_without_internet(computer, monkeypatch) -> None:
    """Six attempts with longer and longer breaks, and then a new day."""
    monkeypatch.setattr(Computer, "has_internet", False)
    tries = computer.run(day(28, "00:00"), day(29, "00:00"))
    clocks = [f"{moment:%H:%M}" for moment in tries]
    assert clocks == ["08:00", "08:30", "09:30", "11:30", "14:30", "18:30"]
    assert computer.sent == []
    monkeypatch.setattr(Computer, "has_internet", True)
    assert computer.run(day(29, "00:00"), day(30, "00:00")) == [day(29)]
    assert "Python Intern" in computer.said


def test_only_the_sources_cannot_be_read(computer, monkeypatch) -> None:
    """Telegram works, so the student gets to know that there was no search."""
    monkeypatch.setattr(Computer, "has_internet", False)
    computer.run(day(28), day(28, "18:00"))
    monkeypatch.setattr(computer, "has_internet", True, raising=False)
    assert computer.start(day(28, "18:30")) == "told"
    assert "could not read any source" in computer.said
    assert computer.start(day(28, "20:00")) == "nothing"


def test_a_clock_that_was_set_back_does_not_block_the_day(computer, monkeypatch) -> None:
    monkeypatch.setattr(Computer, "has_internet", False)
    assert computer.start(day(28, "20:00")) == "offline"
    monkeypatch.setattr(Computer, "has_internet", True)
    assert computer.start(day(28, "09:00")) == "told"


# --- What it tells ---


def test_what_the_message_says(computer, make_job) -> None:
    computer.listings.jobs = [
        make_job(title="R&D <Intern>", company="A&B", url="https://jobs.example.com/1?a=1&b=2"),
        make_job(title="Law Intern", description="Fluent Polish.", url="https://x.example/2"),
    ]
    computer.start(EIGHT)
    (message,) = computer.sent
    assert message["text"].splitlines() == [
        "📋 <b>Daily summary, 28.12.2026</b>",
        "New internship listings in today's search: 2.",
        "Listings that fit you and that I have not told you about yet: 1",
        "",
        "<b>R&amp;D &lt;Intern&gt;</b>",
        "A&amp;B",
        "❔ Not enough information: the hours are not stated",
        "Technical match: <b>74/100</b>",
        '<a href="https://jobs.example.com/1?a=1&amp;b=2">Open listing</a>',
    ]
    assert "reply_markup" not in message, "nothing here prepares or sends an application"


def test_nothing_about_the_student_is_in_it(computer, profile, make_job) -> None:
    """Not the name, the address, the way to work or the hours that are free."""
    computer.listings.jobs = [make_job(), make_job(title="Office Intern", url="https://x.example/2",
        description="Python. 20 hours per week. On-site: ul. Prosta 20, Warszawa")]  # fmt: skip
    computer.start(EIGHT)
    with computer.store() as store:
        reasons = [
            reason for job in store.open_jobs() for reason in job.decision.pros + job.decision.cons
        ]
    assert any("hours" in reason for reason in reasons), "it could have been told"
    private = [profile.name, profile.email, profile.phone, "52.2", "21.0", "Example University"]
    told = [reason for reason in reasons if " " in reason]  # not only the name of a skill
    for word in [*private, *told, "Commute", "min", "classes", "hours a week"]:
        assert word.lower() not in computer.said.lower().replace("summary", ""), word


def test_a_listing_is_told_once(computer, make_job) -> None:
    """Found again the next day, and also on another site."""
    computer.start(day(28))
    computer.listings.jobs = [
        make_job(), make_job(source="linkedin.com alert", url="https://other.example/9"),
        make_job(title="Data Intern", url="https://example.com/2"),
    ]  # fmt: skip
    computer.start(day(29))
    computer.start(day(30))
    assert computer.said.count("Python Intern</b>") == 1
    assert computer.said.count("Data Intern</b>") == 1
    assert "no new listing that fits you" in computer.sent[2]["text"]


def test_what_the_student_has_decided_is_not_told(computer, make_job) -> None:
    computer.listings.jobs = [
        make_job(title=f"Python Intern {n}", url=f"https://x.example/{n}") for n in range(1, 5)
    ]
    computer.telegram_works = False
    assert computer.start(EIGHT) == "untold"
    with computer.store() as store:
        assert len(store.untold_jobs()) == 4
        store.set_status(1, "offered")  # a card with buttons, after /search
        store.set_status(2, "skipped")
        store.mark_applied(3, "manual")
    computer.telegram_works = True
    assert computer.start(EIGHT + WAKE_UP) == "told"
    assert [f"Intern {n}<" in computer.said for n in range(1, 5)] == [False, False, False, True]


def test_the_best_first_and_not_too_many(computer, make_job, profile) -> None:
    computer.listings.jobs = [
        make_job(title=f"Intern {n}", url=f"https://x.example/{n}",
                 description="Python, SQL, backend" if n == 7 else "Python, SQL")
        for n in range(1, 8)
    ]  # fmt: skip
    computer.start(day(28))
    first = computer.sent[0]["text"]
    assert first.count("<b>Intern") == profile.max_offers_per_day == 5
    assert first.index("Intern 7<") < first.index("Intern 1<")
    assert "2 more fit you" in first
    computer.start(day(29))
    assert computer.sent[1]["text"].count("<b>Intern") == 2
    with computer.store() as store:
        offered = [row["offered"] for row in store._db.execute("SELECT offered FROM searches")]
        assert offered == [5, 2], "the history says how many were told"
        assert len(store.jobs("new")) == 7, "being told is no decision"


def test_long_listings_need_several_messages(computer, make_job) -> None:
    computer.listings.jobs = [
        make_job(title=f"Intern {n} " + "&" * 300, url=f"https://x.example/{n}?" + "a" * 900)
        for n in range(1, 6)
    ]
    computer.start(EIGHT)
    assert len(computer.sent) > 1
    assert all(len(message["text"]) <= 4096 for message in computer.sent)
    assert [computer.said.count(f"<b>Intern {n} ") for n in range(1, 6)] == [1] * 5


# --- Without Telegram ---


def test_telegram_is_down(computer) -> None:
    """The search is not repeated for it, and the message comes later."""
    computer.telegram_works = False
    assert computer.start(EIGHT) == "untold"
    assert computer.start(EIGHT + timedelta(minutes=5)) == "nothing"
    computer.telegram_works = True
    assert computer.start(EIGHT + timedelta(minutes=30)) == "told"
    assert computer.listings.asked == 1 and len(computer.sent) == 1
    assert "Python Intern" in computer.said and "today's search: 1" in computer.said


def test_what_could_not_be_told_comes_the_next_day(computer) -> None:
    computer.telegram_works = False
    assert len(computer.run(day(28), day(29, "00:00"))) == 1
    assert sum("api.telegram.org" in one for one in computer.asked_for) == 6
    computer.telegram_works = True
    assert computer.start(day(29)) == "told"
    assert computer.said.count("Python Intern</b>") == 1


def test_telegram_goes_down_between_two_messages(computer, make_job, monkeypatch) -> None:
    computer.listings.jobs = [
        make_job(title=f"Intern {n}", url=f"https://x.example/{n}?" + "a" * 1200)
        for n in range(1, 6)
    ]
    answer = computer.answer

    def first_only(request: httpx.Request) -> httpx.Response:
        computer.telegram_works = not computer.sent
        return answer(request)

    transport = httpx.MockTransport(first_only)
    monkeypatch.setattr(web, "http_client", lambda: httpx.Client(transport=transport))
    assert computer.start(EIGHT) == "untold"
    assert len(computer.sent) == 1
    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(web, "http_client", lambda: httpx.Client(transport=transport))
    computer.telegram_works = True
    assert computer.start(EIGHT + WAKE_UP) == "told"
    assert [computer.said.count(f"<b>Intern {n}<") for n in range(1, 6)] == [1] * 5
    assert computer.listings.asked == 1


# --- A program that ends in the middle, and several at once ---

_SLOW = """
import sys, time
from datetime import datetime
from pathlib import Path
from internship_agent import daily, settings

class Slow:
    name = "slow"
    def fetch(self, wanted):
        print("searching", flush=True)
        time.sleep(60)

daily.build_sources = lambda *_: [Slow()]
daily.Discovery._prepare_timetable = lambda self: None
daily.make_step(settings.load_settings(Path(sys.argv[1])), datetime.fromisoformat(sys.argv[2]))
"""


def test_killed_in_the_middle_of_a_search(computer) -> None:
    """A power cut, or the task manager. Nothing is left locked, and the day is still done."""
    program = subprocess.Popen(
        [sys.executable, "-c", _SLOW, str(computer.home), EIGHT.isoformat()],
        cwd=SRC, stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert program.stdout is not None and program.stdout.readline().strip() == "searching"
        assert computer.start(EIGHT + WAKE_UP) == "busy", "it still runs"
    finally:
        program.kill()
        program.communicate()
    lock = load_settings(computer.home).daily_lock
    with only_one(lock) as is_only:
        assert is_only, "Windows lets go of the lock"
    assert computer.start(EIGHT + timedelta(minutes=5)) == "nothing", "not at once"
    with computer.store() as store:
        assert run_today(store, EIGHT).tries == 1
        _wait_for_silence(store)
    assert computer.start(EIGHT + WAKE_UP) == "told"
    assert computer.said.count("Python Intern</b>") == 1


def _wait_for_silence(store: Store) -> None:
    """A search that says nothing for five minutes is over."""
    progress = store.search_progress()
    assert progress is not None
    old = progress.updated_at - timedelta(minutes=6)
    store.save_progress(progress.model_copy(update={"updated_at": old}))


def test_a_search_that_always_breaks_is_not_repeated_for_ever(computer, monkeypatch) -> None:
    tries = []

    def broken(*_: object) -> None:
        tries.append(1)
        raise ZeroDivisionError

    monkeypatch.setattr(discovery, "search", broken)
    for number in range(48):
        moment = day(28, "00:00") + number * WAKE_UP
        with suppress(ZeroDivisionError):
            computer.start(moment)
    assert len(tries) == 6


def test_ended_right_after_the_message(computer, monkeypatch) -> None:
    """Told twice is better than never: nobody can know whether the student has seen it."""
    monkeypatch.setattr(Store, "note_told", lambda *_: sys.exit("power cut"))
    with pytest.raises(SystemExit):
        computer.start(EIGHT)
    monkeypatch.undo()
    assert len(computer.sent) == 1


def test_several_programs_at_once(computer) -> None:
    """Eight start in the same moment. One searches and tells."""
    gate, said = threading.Barrier(8), []

    def start() -> None:
        gate.wait()
        said.append(computer.start(EIGHT))

    programs = [threading.Thread(target=start) for _ in range(8)]
    for program in programs:
        program.start()
    for program in programs:
        program.join()
    assert said.count("told") == 1 and set(said) <= {"told", "busy", "nothing"}
    assert (computer.listings.asked, len(computer.sent)) == (1, 1)


def test_while_another_one_works(computer) -> None:
    """Also in the moment in which that one no longer searches, but writes its message."""
    with only_one(load_settings(computer.home).daily_lock) as is_only:
        assert is_only
        assert computer.start(EIGHT) == "busy"
    assert computer.asked_for == [] and computer.listings.asked == 0
    assert computer.start(EIGHT) == "told", "that was no attempt"


def test_another_one_has_just_finished(computer, monkeypatch) -> None:
    """The day was still open when this one looked, and is done when it gets the lock."""

    @contextmanager
    def later(path: Path) -> Iterator[bool]:
        monkeypatch.setattr(daily, "only_one", only_one)
        assert computer.start(EIGHT) == "told"
        with only_one(path) as is_only:
            yield is_only

    monkeypatch.setattr(daily, "only_one", later)
    assert computer.start(EIGHT) == "nothing"
    assert (computer.listings.asked, len(computer.sent)) == (1, 1)


def test_while_the_student_searches_in_the_dashboard(computer) -> None:
    """That is no failed attempt: it goes on as soon as the other search is done."""
    now = datetime.now(UTC)
    other = SearchProgress(token="x", origin="panel", started_at=now, updated_at=now)
    with computer.store() as store:
        assert store.claim_search(other, now)
        assert computer.start(EIGHT) == "busy"
        assert run_today(store, EIGHT).tries == 0
        store.save_progress(other.model_copy(update={"stage": "done"}))
    assert computer.start(EIGHT + timedelta(minutes=1)) == "told"


def test_a_search_by_hand_changes_nothing_for_the_day(computer) -> None:
    now = datetime.now(UTC)
    with computer.store() as store:
        store.add_search(3, 0, 0, started_at=now, origin="panel")
    assert computer.start(EIGHT) == "told"


def test_a_second_bot_does_not_start(computer, monkeypatch) -> None:
    settings = load_settings(computer.home)
    monkeypatch.setattr(cli, "serve", lambda *_: pytest.fail("two of them would share the presses"))
    with only_one(settings.bot_lock) as is_only:
        assert is_only
        for start in (cli.start, lambda own: cli.demo(lambda: own, on_telegram=True)):
            with pytest.raises(cli.SetupProblem, match="is running already"):
                start(settings)


def test_a_damaged_note_about_the_day_is_replaced(computer) -> None:
    with computer.store() as store:
        store.set_meta("daily_run", "{half")
    assert computer.start(EIGHT) == "told"


# --- What it can never do ---


def test_it_loads_nothing_that_prepares_or_sends() -> None:
    code = (
        "import sys, internship_agent.daily;"
        "bad = {'assistant', 'bot', 'drafts', 'gmail', 'google_account', 'app', "
        "'letters', 'cv_files', 'inbox', 'planner'};"
        "print(sorted(m for m in sys.modules if m.split('.')[0] in {'anthropic', 'smtplib', "
        "'imaplib'} or (m.startswith('internship_agent.') and m.split('.')[-1] in bad)))"
    )
    answer = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=SRC, check=True
    )
    assert answer.stdout.strip() == "[]"


def test_no_email_and_no_paid_ai_whatever_the_settings_say(computer, monkeypatch) -> None:
    import imaplib
    import smtplib

    def never(*_: object, **__: object) -> None:
        pytest.fail("the daily run has no business here")

    for library, name in ((smtplib, "SMTP"), (smtplib, "SMTP_SSL"), (imaplib, "IMAP4_SSL")):
        monkeypatch.setattr(library, name, never)
    for name, value in {
        "SEND_EMAILS": "true", "GMAIL_ADDRESS": "alex@example.com", "GMAIL_APP_PASSWORD": "x",
        "READ_REPLIES": "true", "AI_MODE": "quality", "ANTHROPIC_API_KEY": "sk-pretend",
    }.items():  # fmt: skip
        monkeypatch.setenv(name, value)
    assert computer.start(EIGHT) == "told"
    assert not (computer.home / "private" / "outbox").exists()
    with computer.store() as store:
        (calls,) = store._db.execute("SELECT COUNT(*) FROM ai_calls").fetchone()
        assert calls == 0 and store.draft(1) is None and store.job(1).status == "new"
    hosts = {one for one in computer.asked_for if not one.startswith("GET ")}
    assert hosts == {"POST api.telegram.org"}


@pytest.mark.parametrize(
    "address",
    [
        "https://api.telegram.org/bot1:secret/sendDocument",
        "https://api.telegram.org/bot1:secret/getUpdates",
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
        "https://jobs.example.com/apply/sendMessage",
    ],
)
def test_its_way_out_leads_to_one_message_only(address: str) -> None:
    with telling_client() as client, pytest.raises(OnlyTelling) as refused:
        client.post(address, json={})
    assert "secret" not in str(refused.value)


def test_the_daily_run_has_no_other_way_out(computer, monkeypatch) -> None:
    """Even if a mistake in the program tried to: neither the search nor the message can."""

    class Careless:
        def __init__(self, client: httpx.Client, _: object) -> None:
            self.client = client

        def send(self, _: str) -> None:
            self.client.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send")

    with monkeypatch.context() as patch, pytest.raises(OnlyTelling):
        patch.setattr(daily, "own_chat", Careless)
        computer.start(EIGHT)
    with monkeypatch.context() as patch, pytest.raises(OnlyReading):
        patch.setattr(daily, "build_sources", lambda client, *_: [client.post("https://x.example")])
        computer.start(EIGHT)
    assert not [one for one in computer.asked_for if one.startswith("POST")]


# --- The program itself ---


def _program(home: Path, **env: str) -> subprocess.CompletedProcess[str]:
    import os

    clean = {name: value for name, value in os.environ.items() if name != "RUN_AT"}
    return subprocess.run(
        [sys.executable, "-m", "internship_agent.daily"],
        env={**clean, "PYTHONPATH": str(SRC), **env},
        cwd=home, capture_output=True, encoding="utf-8", timeout=60, check=False,
    )  # fmt: skip


def test_it_finds_its_files_where_windows_starts_it(computer) -> None:
    """In the folder of the installation, without a window: what goes wrong stands in the log."""
    log = computer.home / "private" / "run" / "daily.log"
    assert _program(computer.home, RUN_AT="off").returncode == 0
    assert log.read_text(encoding="utf-8") == "", "nothing to say when nothing is due"
    (computer.home / "private" / "profile.yaml").write_text("name: [Alex", encoding="utf-8")
    done = _program(computer.home, TELEGRAM_BOT_TOKEN="")  # so that it writes to nobody
    assert done.returncode == 1
    text = log.read_text(encoding="utf-8")
    assert "Nothing was done" in text and "profile.yaml" in text
    assert done.stdout == done.stderr == "" and "Alex" not in text and BOT_TOKEN not in text


@pytest.fixture
def own_log(computer, monkeypatch):
    import logging

    logger = logging.getLogger("internship_agent")
    before = logger.handlers[:], logger.level, logger.propagate
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(computer.home))
    monkeypatch.setenv("RUN_AT", "00:00")
    yield computer.home / "private" / "run" / "daily.log"
    for handler in set(logger.handlers) - set(before[0]):
        handler.close()
    logger.handlers, logger.level, logger.propagate = before


@pytest.mark.parametrize("problem", [None, "sources", "telegram", "unexpected"])
def test_the_log_names_no_person_no_listing_and_no_key(
    computer, own_log, monkeypatch, profile, problem
) -> None:
    if problem == "sources":
        monkeypatch.setattr(Computer, "has_internet", False)
    computer.telegram_works = problem != "telegram"
    if problem == "unexpected":

        def broken(*_: object) -> None:
            raise ValueError(f"{profile.name} {BOT_TOKEN} Python Intern")

        monkeypatch.setattr(discovery, "search", broken)
        with pytest.raises(SystemExit):
            daily.main()
    else:
        daily.main()
    text = own_log.read_text(encoding="utf-8")
    expected = {
        None: "Done for today", "sources": "No source could be read",
        "telegram": "the message is not", "unexpected": "ValueError at",
    }[problem]  # fmt: skip
    assert expected in text
    for word in (BOT_TOKEN, str(OWNER), profile.name, profile.email, "Python Intern", "Acme"):
        assert word not in text


@pytest.mark.parametrize("broken", ["profile", "settings", "database", "unexpected"])
def test_a_run_that_cannot_work_says_so_once_a_day(
    computer, own_log, monkeypatch, profile, broken
) -> None:
    private = computer.home / "private"
    if broken == "profile":
        (private / "profile.yaml").write_text(f"name: [{profile.name}", encoding="utf-8")
    elif broken == "settings":
        monkeypatch.setenv("AI_ASSESSMENTS_PER_DAY", "many")
    elif broken == "database":
        (private / "agent.db").write_bytes(b"no database" * 100)
    else:

        def fails(*_: object) -> None:
            raise ValueError(profile.name)

        monkeypatch.setattr(daily, "build_sources", fails)
    for _ in range(3):
        with pytest.raises(SystemExit) as end:
            daily.main()
        assert end.value.code == 1
    (message,) = computer.sent
    assert "Günlük arama çalışamadı" in message["text"]
    assert "daily search could not run" in message["text"]
    for word in (profile.name, profile.email, "profile.yaml", str(computer.home), "ValueError"):
        assert word not in message["text"], "the reason stays on the computer"


def test_the_warning_comes_when_the_search_is_due_and_again_the_next_day(computer) -> None:
    daily._warn(computer.home, day(11, "07:59"))
    assert computer.sent == [], "not in the night"
    for moment in (day(11, "08:00"), day(11, "23:59"), day(12, "00:01"), day(12, "08:00")):
        (computer.home / "private" / "run").mkdir(exist_ok=True)
        daily._warn(computer.home, moment)
    assert len(computer.sent) == 2


def test_a_warning_that_telegram_did_not_take_is_tried_again(computer) -> None:
    (computer.home / "private" / "run").mkdir()
    computer.telegram_works = False
    with pytest.raises(TelegramError):
        daily._warn(computer.home, EIGHT)
    computer.telegram_works = True
    daily._warn(computer.home, EIGHT)
    daily._warn(computer.home, EIGHT)
    assert len(computer.sent) == 1


def test_without_a_daily_search_nothing_is_missed(computer, monkeypatch) -> None:
    monkeypatch.setenv("RUN_AT", "off")
    daily._warn(computer.home, EIGHT)
    monkeypatch.setenv("RUN_AT", "at eight")  # Broken itself, so the usual time counts.
    (computer.home / "private" / "run").mkdir()
    daily._warn(computer.home, day(11, "07:00"))
    assert computer.sent == []
    daily._warn(computer.home, EIGHT)
    assert len(computer.sent) == 1


@pytest.mark.parametrize(
    ("last_run", "now", "since"),
    [
        ("2026-12-15", day(16, "23:59"), None),
        ("2026-12-15", day(17, "00:01"), date(2026, 12, 15)),
        ("2026-12-17", day(17), None),
        ("2026-12-19", day(17), None),
        (None, day(17), None),
        ("damaged", day(17), None),
    ],
)
def test_when_the_last_run_is_too_old(last_run, now, since) -> None:
    assert overdue_since(now, "08:00", last_run) == since
    assert overdue_since(now, None, last_run) is None


def test_a_search_by_hand_does_not_hide_a_broken_daily_run(computer) -> None:
    computer.start(day(11))
    with computer.store() as store:
        store.add_search(3, 0, 0, started_at=day(13), origin="panel")
        last = store.get_meta("last_run")
    assert overdue_since(day(14), "08:00", last) == date(2026, 12, 11)


def test_the_fixed_offset_of_windows_is_understood(computer) -> None:
    here = EIGHT.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert computer.start(here) == "told"
