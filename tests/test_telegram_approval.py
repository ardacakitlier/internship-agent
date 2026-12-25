"""What may never happen on Telegram: an email without the owner's own yes to exactly that email.

The program runs as `start` does, against a pretend Telegram with several accounts.
"""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from internship_agent import app as app_module
from internship_agent.app import App, serve
from internship_agent.settings import load_settings
from internship_agent.telegram import TelegramChat
from tests_support import BOT_TOKEN, GROUP, OWNER, STRANGER, FakeTelegram


class Listings:
    name = "fake"

    def __init__(self, *jobs) -> None:
        self.jobs = jobs
        self.asked = 0

    def fetch(self, wanted):
        self.asked += 1
        return list(self.jobs)


class RealMailer:
    """As Gmail would be: what arrives here has left the computer."""

    is_test = False

    def __init__(self) -> None:
        self.sent: list = []

    def send(self, message) -> None:
        self.sent.append(message)


@pytest.fixture
def program(tmp_path: Path, monkeypatch, profile, make_job, store, cv):
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    monkeypatch.delenv("SEND_EMAILS", raising=False)

    class Program:
        telegram, mailer = FakeTelegram(), RealMailer()
        listings = Listings(make_job(), make_job(title="Data Intern", url="https://example.com/2"))
        outbox = tmp_path / "private" / "outbox"

        def __init__(self) -> None:
            self.store, self.cv = store, cv
            monkeypatch.setattr(app_module, "build_sources", lambda *_: [self.listings])

        def run(self, *steps, is_test: bool = False, run_at: str = "00:00") -> None:
            """One start of the program, until nothing is left to do. The database and chat stay."""
            chat = TelegramChat(self.telegram.client(), BOT_TOKEN, str(OWNER))
            monkeypatch.setenv("RUN_AT", run_at)
            settings = load_settings(tmp_path)
            app = App(settings, profile, self.telegram.client(), store, chat, cv)
            if not is_test:
                app.bot._mailer = self.mailer
            self.app = app
            # The daily search only tells. The cards with buttons come when the owner asks.
            is_first = not store.jobs("offered") and run_at != "off"
            asks = [lambda: self.telegram.write("/search")] if is_first else []
            self.telegram.script = [*asks, *steps]
            with pytest.raises(KeyboardInterrupt):
                serve(app, chat, settings.run_at)
            app.close()

        def press(self, action: str, message: int = 0, **who):
            return lambda: self.telegram.press(action, message, **who)

        def prepare(self, job_id: int = 1) -> int:
            """Returns the message with the preview."""
            self.run(self.press(f"apply:{job_id}"))
            assert self.telegram.buttons() == [
                f"cv:{job_id}", f"send:{job_id}", f"cancel:{job_id}",
            ]  # fmt: skip
            return self.telegram.last_id

        @property
        def saved(self) -> int:
            return len(list(self.outbox.glob("*.eml")))

    return Program()


# --- Who may use the bot ---


@pytest.mark.parametrize(
    "who",
    [
        {"sender": STRANGER},
        {"sender": STRANGER, "chat": GROUP},
        {"sender": OWNER, "chat": GROUP},
        # Cannot come from Telegram: the owner's private chat, but pressed by somebody else.
        {"sender": STRANGER, "chat": OWNER},
    ],
)
def test_nobody_else_can_do_anything(program, caplog, who) -> None:
    caplog.set_level(logging.INFO)
    preview = program.prepare()
    said, history = len(program.telegram.sent), program.store._db.total_changes
    actions = ("send", "cv", "cancel", "skip", "apply", "manual", "interview", "insent")
    presses = [program.press(f"{name}:1", preview, **who) for name in actions]

    def write() -> None:
        for text in ("/ara", "/durum", "secret words of a stranger"):
            program.telegram.write(text, who["sender"], who.get("chat"))
        reply = {"message_id": preview}
        program.telegram.write("change it", who["sender"], who.get("chat"), reply_to_message=reply)

    searches = program.listings.asked
    program.run(*presses, write)
    assert program.mailer.sent == [] and program.telegram.files == []
    assert len(program.telegram.sent) == said, "a stranger gets no answer"
    assert program.store._db.total_changes == history and program.listings.asked == searches
    assert caplog.text.count("Ignored from another Telegram account or chat") == len(actions) + 1
    assert "stranger" not in caplog.text and str(STRANGER) not in caplog.text

    program.run(program.press("send:1", preview))
    assert len(program.mailer.sent) == 1, "the owner's own button still works"


# --- What counts as a yes ---


def test_preparing_is_no_permission_to_send(program) -> None:
    program.prepare()
    assert program.mailer.sent == [] and program.store.draft(1).status == "draft"
    assert program.store.job(1).status == "offered"


def test_silence_sends_nothing(program) -> None:
    """Weeks go by with an open preview: reminders, searches and new starts."""
    program.prepare()
    for week in range(1, 5):
        program.run(lambda: None, lambda: None)
        program.app.bot.planner.remind(datetime.now(UTC) + timedelta(weeks=week))
        program.app.bot.ask_about_unconfirmed()
        program.store.set_meta("last_run", "2000-01-01")
        program.store.delete_meta("daily_run")  # as on a new day
    assert program.listings.asked >= 4
    assert program.mailer.sent == [] and program.saved == 0
    assert program.store.draft(1).status == "draft"


def test_each_application_needs_its_own_yes(program) -> None:
    first, second = program.prepare(1), program.prepare(2)
    program.run(program.press("send:1", first))
    assert len(program.mailer.sent) == 1
    program.run(program.press("send:2", first), program.press("send:1", second))
    assert len(program.mailer.sent) == 1, "a button counts for its own application only"
    program.run(program.press("send:2", second))
    assert len(program.mailer.sent) == 2


@pytest.mark.parametrize("is_test", [True, False])
def test_a_double_tap_makes_one_email(program, is_test) -> None:
    """Both presses can arrive at once, before the first one is answered."""
    program.run(program.press("apply:1"), is_test=is_test)
    preview = program.telegram.last_id

    def tap_twice() -> None:
        program.telegram.press("send:1", preview)
        program.telegram.press("send:1", preview)

    program.run(tap_twice, program.press("send:1", preview), is_test=is_test)
    program.run(program.press("send:1", preview), is_test=is_test)
    assert (program.saved, len(program.mailer.sent)) == ((1, 0) if is_test else (0, 1))
    assert ("already saved" if is_test else "already handled") in program.telegram.last


def test_a_test_email_can_be_saved_again_after_a_new_preview(program) -> None:
    for number in (1, 2):
        program.run(program.press("apply:1"), is_test=True)
        program.run(program.press("send:1", program.telegram.last_id), is_test=True)
        assert program.saved == number


def test_another_recipient_needs_another_yes(program) -> None:
    preview = program.prepare()
    with program.store._db as db:
        db.execute("UPDATE drafts SET recipient = 'other@example.com'")
    program.run(program.press("send:1", preview))
    assert program.mailer.sent == []
    assert "other@example.com" in program.telegram.last
    new = program.telegram.last_id
    program.run(program.press("send:1", preview))
    assert program.mailer.sent == [], "the old button stays closed"
    program.run(program.press("send:1", new))
    assert [message["To"] for message in program.mailer.sent] == ["other@example.com"]


# --- Looking at everything first ---


def test_the_cv_can_be_opened_before_the_yes(program) -> None:
    """The bytes that are shown are the bytes that are sent. They go to the owner only."""
    program.cv.write_bytes(b"%PDF-1.4 one CV")
    preview = program.prepare()
    for part in ("jobs@example.com", "CV_Alex_Example.pdf", "Alex Example"):
        assert part in program.telegram.last
    assert program.telegram.files == [], "the file is not shown without being asked for"
    program.run(program.press("cv:1", preview))
    assert program.telegram.files == [(OWNER, "CV_Alex_Example.pdf", b"%PDF-1.4 one CV")]
    assert program.mailer.sent == [] and program.store.draft(1).status == "draft"
    program.run(program.press("send:1", preview))
    ((attached,),) = [list(message.iter_attachments()) for message in program.mailer.sent]
    assert attached.get_content() == program.telegram.files[0][2]


def test_a_cv_that_changed_is_not_shown_as_the_old_one(program) -> None:
    preview = program.prepare()
    program.cv.write_bytes(b"%PDF-1.4 another CV")
    program.run(program.press("cv:1", preview))
    assert program.telegram.files == []
    new = program.telegram.last_id
    assert new != preview and "send:1" in program.telegram.buttons()
    program.run(program.press("send:1", preview), program.press("cv:1", preview))
    assert program.mailer.sent == [] and program.telegram.files == []
    program.run(program.press("cv:1", new))
    assert program.telegram.files[0][2] == b"%PDF-1.4 another CV"


def test_the_cv_can_still_be_opened_after_a_test(program) -> None:
    program.run(program.press("apply:1"), is_test=True)
    preview = program.telegram.last_id
    program.run(program.press("send:1", preview), program.press("cv:1", preview), is_test=True)
    assert (program.saved, len(program.telegram.files)) == (1, 1)


def test_a_missing_cv_is_said_and_nothing_is_shown(program) -> None:
    preview = program.prepare()
    program.cv.unlink()
    program.run(program.press("cv:1", preview))
    assert program.telegram.files == [] and "cv.pdf" in program.telegram.last


# --- What Telegram gets to know ---


def test_the_folders_of_this_computer_stay_on_it(program, tmp_path: Path) -> None:
    """The name of the user's folder is often the name of the person."""
    program.run(program.press("apply:1"), is_test=True)
    program.run(program.press("send:1", program.telegram.last_id), is_test=True)
    assert "outbox/" in program.telegram.last
    program.run(program.press("apply:1"), is_test=True)
    program.outbox.rename(tmp_path / "gone")
    program.outbox.write_text("a file where the folder should be")
    program.run(program.press("send:1", program.telegram.last_id), is_test=True)
    assert "Could not send" in program.telegram.last
    said = " ".join(message["text"] for message in program.telegram.sent)
    assert str(tmp_path) not in said and tmp_path.name not in said


# --- No search of its own ---


def test_without_the_daily_search_only_the_owner_starts_one(program) -> None:
    program.run(lambda: program.telegram.write("/help"), run_at="off")
    assert program.listings.asked == 0 and program.store.get_meta("last_run") is None
    assert "daily search is off" in program.telegram.last
    program.run(lambda: program.telegram.write("/search"), run_at="off")
    assert program.listings.asked == 1
    assert any("apply:1" in str(message) for message in program.telegram.sent)
