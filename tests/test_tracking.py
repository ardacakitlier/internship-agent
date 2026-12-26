"""From an email in the inbox to a stage, with a pretend inbox and a pretend Telegram."""

import imaplib
import logging
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import ClassVar

import httpx
import pytest

from internship_agent import app as app_module
from internship_agent.app import App, build_drafts, first_day, serve
from internship_agent.inbox import Inbox, InboxError, open_inbox
from internship_agent.models import Letter
from internship_agent.settings import load_settings
from internship_agent.store import REPLIES_FAILED_AT, REPLIES_READ_AT, Store
from internship_agent.telegram import TelegramChat, TelegramError
from test_start import PretendTelegram

LETTER = Letter(subject="Hello", body="Text")


def answer(text: str, number: int = 1) -> bytes:
    message = EmailMessage()
    message["From"] = "Acme HR <hr@acme.example>"
    message["Subject"] = "SECRET-SUBJECT"
    message["Date"] = datetime.now(UTC) + timedelta(seconds=number)
    message["Message-ID"] = f"<answer-{number}@acme.example>"
    message["In-Reply-To"] = "<sent-1@example.com>"
    message.set_content(f"SECRET-TEXT. {text}")
    return bytes(message)


class Server:
    """Gmail over IMAP, as far as this program uses it."""

    mails: ClassVar[list[bytes]] = []
    calls: ClassVar[list[tuple]] = []
    is_down: ClassVar[bool] = False
    refuses: ClassVar[str] = ""

    def __init__(self, *_: object, **__: object) -> None:
        self.calls.append(("connect",))
        if self.is_down:
            raise OSError("no route <to> host")

    def __enter__(self) -> "Server":
        return self

    def __exit__(self, *_: object) -> None: ...

    def login(self, *_: object) -> None:
        if self.refuses == "login":
            raise imaplib.IMAP4.error("SECRET-SERVER for alex@example.com")

    def _status(self, command: str) -> str:
        return "NO" if self.refuses == command else "OK"

    def select(self, *args: object, **options: object) -> tuple[str, list[bytes]]:
        self.calls.append(("select", args, options))
        return self._status("select"), [b"1"]

    def search(self, _: None, *criteria: str) -> tuple[str, list[bytes]]:
        self.calls.append(("search", *criteria))
        numbers = b" ".join(str(n + 1).encode() for n in range(len(self.mails)))
        return self._status("search"), [b"" if self.refuses == "search" else numbers]

    def fetch(self, numbers: str, what: str) -> tuple[str, list]:
        self.calls.append(("fetch", numbers, what))
        is_header = "HEADER" in what
        if self.refuses == ("headers" if is_header else "text"):
            return "NO", [None]
        return "OK", [
            part
            for number in numbers.split(",")
            for mail in [self.mails[int(number) - 1]]
            for part in ((number.encode(), mail.partition(b"\n\n")[0] if is_header else mail), b")")
        ]


@pytest.fixture
def world(tmp_path: Path, monkeypatch, profile, make_job, store: Store, cv):
    monkeypatch.setattr(imaplib, "IMAP4_SSL", Server)
    monkeypatch.setattr(app_module, "build_sources", lambda *_: [])
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    for name, value in {
        "USE_CLAUDE": "false", "SEND_EMAILS": "false", "READ_REPLIES": "true",
        "GMAIL_ADDRESS": "alex@example.com", "GMAIL_APP_PASSWORD": "x",
    }.items():  # fmt: skip
        monkeypatch.setenv(name, value)
    Server.mails, Server.calls, Server.is_down, Server.refuses = [], [], False, ""
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.save_draft(1, LETTER, "hash")
    store.mark_applied(1, "sent")
    store._db.execute(  # As a version that still sent emails left it
        "UPDATE drafts SET mail_id = '<sent-1@example.com>', recipient = 'jobs@acme.example'"
    )
    store._db.commit()

    class World:
        telegram = PretendTelegram()

        def app(self) -> App:
            client = httpx.Client(transport=httpx.MockTransport(self.telegram))
            self.chat = TelegramChat(client, "1:token", "42")
            settings = load_settings(tmp_path)
            drafts = build_drafts(settings)
            return App(settings, profile, client, store, self.chat, cv, drafts)

    return World()


def test_from_the_inbox_to_a_stage(world, store: Store) -> None:
    Server.mails = [answer("We would like to invite you to an interview.")]
    with pytest.raises(KeyboardInterrupt):
        serve(world.app(), world.chat, "00:00")
    assert world.telegram.pressed == ["interview:1"]
    assert store.job(1).stage == "interview"


def test_an_answer_is_reported_once_and_never_quoted(world, store: Store, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    Server.mails = [answer("We would like to invite you to an interview.")]
    app = world.app()
    app.check_replies()
    app.check_replies()
    (text,) = world.telegram.sent
    everything = "\n".join([text, caplog.text, *store._db.iterdump()])
    assert "SECRET" not in everything
    assert "hr@acme.example" not in everything and "answer-1" not in everything
    assert store.get_meta(REPLIES_READ_AT)


def test_mails_about_a_known_interview_are_announced_without_a_question(
    world, store: Store
) -> None:
    store.set_stage(1, "interview", 1)
    app = world.app()
    Server.mails = [answer("Shall we schedule the interview for Tuesday?")]
    app.check_replies()
    (text,) = world.telegram.sent
    assert "another email" in text and "The stage stays" in text and "Interview" in text
    Server.mails = [*Server.mails, answer("We are happy to offer you the internship.", 2)]
    app.check_replies()
    assert len(world.telegram.sent) == 2
    rows = store._db.execute("SELECT kind, status FROM replies ORDER BY received_at").fetchall()
    assert [tuple(row) for row in rows] == [("interview", "settled"), ("job_offer", "open")]


def test_the_inbox_is_never_changed(world) -> None:
    Server.mails = [answer("Thank you for applying.")]
    world.app().check_replies()
    assert ("select", ("INBOX",), {"readonly": True}) in Server.calls
    assert {call[0] for call in Server.calls} == {"connect", "select", "search", "fetch"}
    assert all("PEEK" in call[2] for call in Server.calls if call[0] == "fetch")


def test_the_inbox_stays_closed_without_a_reason(world, store: Store, monkeypatch) -> None:
    monkeypatch.setenv("READ_REPLIES", "false")
    world.app().check_replies()
    monkeypatch.setenv("READ_REPLIES", "true")
    store.set_stage(1, "rejection", 1)
    world.app().check_replies()
    assert Server.calls == [], "switched off, or nothing to wait for"


def test_reading_replies_is_off_until_the_student_wants_it(make_settings) -> None:
    assert make_settings().read_replies is False


def test_only_new_emails_are_looked_at(world, store: Store) -> None:
    store.set_meta(REPLIES_READ_AT, "2099-03-04T10:00:00+00:00")
    world.app().check_replies()
    assert ("search", "SINCE", "02-Mar-2099") in Server.calls


def test_an_application_confirmed_late_is_looked_for_from_the_day_it_left(
    world, store: Store
) -> None:
    """The student looked into Sent days later. The company may have answered at once."""
    store.mark_applied(1, "sent")
    store._db.executescript(
        """DELETE FROM events;
           INSERT INTO events (job_id, kind, at) VALUES (1, 'sending', '2026-12-01 10:00:00');
           UPDATE drafts SET updated_at = '2026-12-10 10:00:00'"""
    )
    (sent,) = store.sent_applications()
    assert (sent.applied_at.day, sent.open_since.day) == (1, 10)
    assert first_day([sent], None).isoformat() == "2026-11-29"
    assert first_day([sent], "2026-12-08T10:00:00+00:00").isoformat() == "2026-11-29"
    assert first_day([sent], "2026-12-12T10:00:00+00:00").isoformat() == "2026-12-10"


def test_an_application_made_by_hand_after_a_failed_email_has_its_own_day(
    world, store: Store
) -> None:
    store.mark_applied(1, "manual")
    store._db.executescript(
        """DELETE FROM events;
           INSERT INTO events (job_id, kind, at) VALUES (1, 'sending', '2026-12-01 10:00:00');
           UPDATE drafts SET updated_at = '2026-12-10 10:00:00'"""
    )
    (sent,) = store.sent_applications()
    assert sent.applied_at.day == 10


def test_a_corrected_rejection_is_looked_for_again(world, store: Store) -> None:
    """Nobody read the inbox for it in the meantime."""
    store.set_stage(1, "rejection", 1)
    store._db.execute("UPDATE drafts SET updated_at = '2026-12-01 10:00:00'")
    store.set_stage(1, None, 1)
    (sent,) = store.sent_applications()
    before = datetime.now(UTC) - timedelta(days=1)
    assert first_day([sent], before.isoformat()).isoformat() == "2026-11-29"


@pytest.mark.parametrize("command", ["select", "search", "headers", "text"])
def test_a_refused_command_is_not_an_empty_inbox(world, store: Store, command) -> None:
    Server.mails = [answer("We would like to invite you to an interview.")]
    app = world.app()
    Server.refuses = command
    app.check_replies()
    assert store.get_meta(REPLIES_READ_AT) is None and store.get_meta(REPLIES_FAILED_AT)
    Server.refuses = ""
    app.check_replies()
    assert "invitation to an interview" in world.telegram.sent[-1]
    assert store.get_meta(REPLIES_READ_AT)


def test_words_of_the_server_are_never_repeated(world, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    Server.refuses = "login"
    world.app().check_replies()
    (text,) = world.telegram.sent
    assert "GMAIL_APP_PASSWORD" in text
    assert "SECRET" not in text + caplog.text and "alex@" not in text + caplog.text


def test_only_the_beginning_of_an_email_is_downloaded(world) -> None:
    Server.mails = [answer("Thank you for applying.")]
    world.app().check_replies()
    assert ("fetch", "1", "(BODY.PEEK[]<0.500000>)") in Server.calls


def test_an_unreachable_inbox_is_told_once(world, store: Store) -> None:
    app = world.app()
    Server.is_down = True
    app.check_replies()
    app.check_replies()
    (text,) = world.telegram.sent
    assert "could not be reached" in text and "route" not in text
    Server.is_down = False
    app.check_replies()
    assert store.get_meta(REPLIES_FAILED_AT) is None
    Server.is_down = True
    app.check_replies()
    assert len(world.telegram.sent) == 2, "a new problem after it had worked"


def test_an_answer_is_not_lost_when_telegram_is_down(world, store: Store, monkeypatch) -> None:
    Server.mails = [answer("We are happy to offer you the internship.")]
    app = world.app()
    with monkeypatch.context() as broken:
        broken.setattr(
            app.bot, "report_reply", lambda *_: (_ for _ in ()).throw(TelegramError("down"))
        )
        app.check_replies()
    assert store.get_meta(REPLIES_READ_AT) is None, "the same days are read again"
    app.check_replies()
    assert "job offer" in world.telegram.sent[0]
    assert store.get_meta(REPLIES_READ_AT)


def test_an_answer_that_telegram_refuses_holds_nothing_up(world, store: Store, monkeypatch) -> None:
    """Neither the other answers, nor the buttons of the student."""
    Server.mails = [answer("Thank you for applying."), answer("We offer you a video call.", 2)]
    app = world.app()
    report, checks = app.bot.report_reply, []

    def refuse_first(kind, jobs):
        checks.append(kind)
        if kind == "received":
            raise TelegramError("message rejected")
        return report(kind, jobs)

    monkeypatch.setattr(app.bot, "report_reply", refuse_first)
    with pytest.raises(KeyboardInterrupt):
        serve(app, world.chat, "00:00")
    assert checks == ["received", "interview"], "one look, although one message was refused"
    assert world.telegram.pressed == ["interview:1"] and store.job(1).stage == "interview"


def test_a_broken_connection_does_not_repeat_the_look_at_once(world, store, monkeypatch) -> None:
    app, looks = world.app(), []

    def fail() -> None:
        looks.append(1)
        raise TelegramError("down")

    monkeypatch.setattr(app, "check_replies", fail)
    with pytest.raises(KeyboardInterrupt):
        serve(app, world.chat, "00:00")
    assert len(looks) == 1


def test_headers_are_read_in_parts(world) -> None:
    Server.mails = [answer("Thank you for applying.", number) for number in range(450)]
    with open_inbox("a", "b") as inbox:
        numbers = inbox.find(datetime(2026, 2, 3).date())
        assert len(list(inbox.headers(numbers))) == 450
    fetches = [call for call in Server.calls if call[0] == "fetch"]
    assert [len(call[1].split(",")) for call in fetches] == [200, 200, 50]
    assert ("search", "SINCE", "03-Feb-2026") in Server.calls


def test_a_message_that_disappeared(world) -> None:
    class Empty:
        def fetch(self, *_: object) -> tuple[str, list]:
            return "OK", [None]

    assert Inbox(Empty()).message("1") is None  # type: ignore[arg-type]


def test_news_about_another_message_is_not_the_answer(world) -> None:
    class Chatty:
        def fetch(self, *_: object) -> tuple[str, list]:
            return "OK", [b"3 (FLAGS (Seen))", (b"1 (BODY[]<0> {5}", b"Hello"), b")"]

    assert Inbox(Chatty()).message("1") == b"Hello"  # type: ignore[arg-type]


def test_a_lost_connection_has_one_kind_of_error(world) -> None:
    for lost in (imaplib.IMAP4.abort("SECRET"), OSError("SECRET")):
        with pytest.raises(InboxError, match=r"^Gmail could not be reached$"), open_inbox("a", "b"):
            raise lost
    with (
        pytest.raises(InboxError, match=r"^Gmail gave an unexpected answer$"),
        open_inbox("a", "b"),
    ):
        raise imaplib.IMAP4.error("SECRET")


# --- What is stored ---


def test_a_stage_needs_an_application(store: Store, make_job) -> None:
    store.add_job(make_job())
    assert store.set_stage(1, "interview", 1) is False
    assert store.job(1).stage is None


def test_a_stage_does_not_make_an_application_newer(world, store: Store) -> None:
    store._db.execute("UPDATE drafts SET updated_at = '2026-01-01 00:00:00'")
    store._db.commit()
    store.set_stage(1, "interview", 1)
    assert store._db.execute("SELECT updated_at FROM drafts").fetchone()[0].startswith("2026-01-01")


def test_the_same_stage_is_recorded_once(world, store: Store) -> None:
    for stage in ("interview", "interview", None, None):
        assert store.set_stage(1, stage, 1)
    kinds = [row["kind"] for row in store._db.execute("SELECT kind FROM events ORDER BY id")]
    assert kinds[-2:] == ["interview", "waiting"] and kinds.count("interview") == 1


def test_an_answer_keeps_the_time_of_the_email(world, store: Store) -> None:
    at = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
    for _ in range(2):
        store.add_reply("key", "rejection", at, 1)
    rows = store._db.execute("SELECT at, detail FROM events WHERE kind = 'answered'").fetchall()
    assert [tuple(row) for row in rows] == [("2026-12-01 09:30:00", "rejection")]
    assert store.knows_reply("key") and not store.knows_reply("other")


def test_a_press_settles_only_what_the_student_could_have_seen(world, store: Store) -> None:
    now = datetime.now(UTC)
    store.add_reply("old", "interview", now, 1, 10)
    store.add_reply("new", "job_offer", now, 1, 20)

    def still_open() -> list[str]:
        rows = store._db.execute("SELECT kind FROM replies WHERE status = 'open'")
        return [row["kind"] for row in rows]

    store.settle_replies(1, 10)
    assert still_open() == ["job_offer"]
    store.set_stage(1, "interview", 15)
    assert still_open() == ["job_offer"]
    store.set_stage(1, "job_offer", 20)
    assert still_open() == []


def test_an_answer_without_a_clear_application_is_only_remembered(world, store: Store) -> None:
    store.add_reply("key", "interview", datetime.now(UTC), None)
    assert store.knows_reply("key")
    assert store._db.execute("SELECT status FROM replies").fetchone()[0] == "settled"


def test_applications_that_no_longer_wait(world, store: Store) -> None:
    assert len(store.sent_applications()) == 1
    store.set_stage(1, "interview", 1)
    assert len(store.sent_applications()) == 1, "an offer or a rejection can follow"
    for stage in ("job_offer", "rejection"):
        store.set_stage(1, stage, 1)
        assert store.sent_applications() == []
    store.set_stage(1, None, 1)
    store._db.execute("UPDATE drafts SET updated_at = datetime('now', '-200 days')")
    assert store.sent_applications() == []
