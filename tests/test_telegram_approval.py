"""What may never happen on Telegram: a draft without the owner's own yes to exactly that email.
And no way through it ends in an email that is sent.

The program runs as `start` does, against a pretend Telegram with several accounts and a pretend
Google that fails the test when anything asks it to send.
"""

import logging
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import httpx
import pytest

from fake_google import ACCESS, CLIENT, REFRESH, FakeGoogle, as_raw, signed_in
from internship_agent import app as app_module
from internship_agent.app import App, build_drafts, serve
from internship_agent.gmail import GmailDrafts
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


@pytest.fixture
def program(tmp_path: Path, monkeypatch, profile, make_job, store, cv):
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    # An old setting that has no effect any more. It may stand in the .env of a student.
    monkeypatch.setenv("SEND_EMAILS", "true")

    def job(**changes):
        text = "Python and SQL. Send your CV to jobs@acme.example"
        return make_job(**({"source": "greenhouse", "description": text} | changes))

    class Program:
        telegram, google = FakeTelegram(), FakeGoogle()
        listings = Listings(
            job(), job(title="Data Intern", url="https://example.com/2"),
            job(title="Web Intern", url="https://example.com/3", description="Python. SQL. Here."),
        )  # fmt: skip
        outbox = tmp_path / "private" / "outbox"

        def __init__(self) -> None:
            self.store, self.cv = store, cv
            monkeypatch.setattr(app_module, "build_sources", lambda *_: [self.listings])

        def run(self, *steps, is_test: bool = False, run_at: str = "00:00") -> None:
            """One start of the program, until nothing is left to do. The database and chat stay."""
            chat = TelegramChat(self.telegram.client(), BOT_TOKEN, str(OWNER))
            monkeypatch.setenv("RUN_AT", run_at)
            settings = load_settings(tmp_path)
            drafts = build_drafts(settings)
            assert drafts.is_test, "nobody has connected Gmail"
            if not is_test:
                drafts = GmailDrafts(signed_in(tmp_path / "google"), self.google.connect)
            app = App(settings, profile, self.telegram.client(), store, chat, cv, drafts)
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
                f"cv:{job_id}", f"gmail:{job_id}", f"cancel:{job_id}", f"manual:{job_id}",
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
    actions = ("gmail", "send", "cv", "cancel", "skip", "apply", "manual", "interview", "insent",
               "indrafts", "notindrafts")  # fmt: skip
    presses = [program.press(f"{name}:1", preview, **who) for name in actions]

    def write() -> None:
        for text in ("/ara", "/durum", "secret words of a stranger"):
            program.telegram.write(text, who["sender"], who.get("chat"))
        reply = {"message_id": preview}
        program.telegram.write("change it", who["sender"], who.get("chat"), reply_to_message=reply)

    searches = program.listings.asked
    program.run(*presses, write)
    assert program.google.drafts == [] and program.telegram.files == []
    assert len(program.telegram.sent) == said, "a stranger gets no answer"
    assert program.store._db.total_changes == history and program.listings.asked == searches
    assert caplog.text.count("Ignored from another Telegram account or chat") == len(actions) + 1
    assert "stranger" not in caplog.text and str(STRANGER) not in caplog.text

    program.run(program.press("gmail:1", preview))
    assert len(program.google.drafts) == 1, "the owner's own button still works"


# --- What counts as a yes ---


def test_preparing_is_no_permission_for_a_draft(program) -> None:
    program.prepare()
    assert program.google.drafts == [] and program.store.draft(1).status == "draft"
    assert program.store.job(1).status == "offered"


def test_silence_creates_nothing(program) -> None:
    """Weeks go by with an open preview: reminders, searches and new starts."""
    program.prepare()
    for week in range(1, 5):
        program.run(lambda: None, lambda: None)
        program.app.bot.planner.remind(datetime.now(UTC) + timedelta(weeks=week))
        program.app.bot.ask_about_unclear()
        program.store.set_meta("last_run", "2000-01-01")
        program.store.delete_meta("daily_run")  # as on a new day
    assert program.listings.asked >= 4
    assert program.google.drafts == [] and program.saved == 0
    assert program.store.draft(1).status == "draft"


def test_each_application_needs_its_own_yes(program) -> None:
    first, second = program.prepare(1), program.prepare(2)
    program.run(program.press("gmail:1", first))
    assert len(program.google.drafts) == 1
    program.run(program.press("gmail:2", first), program.press("gmail:1", second))
    assert len(program.google.drafts) == 1, "a button counts for its own application only"
    program.run(program.press("gmail:2", second))
    assert len(program.google.drafts) == 2


@pytest.mark.parametrize("is_test", [True, False])
def test_a_double_tap_makes_one_draft(program, is_test) -> None:
    """Both presses can arrive at once, before the first one is answered."""
    program.run(program.press("apply:1"), is_test=is_test)
    preview = program.telegram.last_id

    def tap_twice() -> None:
        program.telegram.press("gmail:1", preview)
        program.telegram.press("gmail:1", preview)

    program.run(tap_twice, program.press("gmail:1", preview), is_test=is_test)
    program.run(program.press("gmail:1", preview), is_test=is_test)
    assert (program.saved, len(program.google.drafts)) == ((1, 0) if is_test else (0, 1))
    assert ("already saved" if is_test else "has NOT been sent") in program.telegram.last


def test_a_trial_file_can_be_saved_again_after_a_new_preview(program) -> None:
    for number in (1, 2):
        program.run(program.press("apply:1"), is_test=True)
        program.run(program.press("gmail:1", program.telegram.last_id), is_test=True)
        assert program.saved == number


def test_a_listing_that_changed_needs_another_yes(program) -> None:
    """The company names another address after the preview was shown."""
    preview = program.prepare()
    new_text = "Python and SQL. Send your CV to career@acme.example"
    with program.store._db as db:
        db.execute("UPDATE jobs SET job = json_set(job, '$.description', ?)", (new_text,))
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == []
    assert "career@acme.example" in program.telegram.last
    new = program.telegram.last_id
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == [], "the old button stays closed"
    program.run(program.press("gmail:1", new))
    assert [message["To"] for message in program.google.drafts] == ["career@acme.example"]


def test_a_page_that_lost_its_text_before_the_offer_gives_no_address(program) -> None:
    """The daily search found the listing, and the page is empty when the student first asks."""
    full = program.listings.jobs[0]
    program.store.add_search_results([full], complete=[("greenhouse", "Acme")])
    program.listings.jobs = (
        full.model_copy(update={"description": ""}),
        *program.listings.jobs[1:],
    )
    program.run()
    assert program.store.job(1).status == "offered"
    for _ in range(2):
        program.run(program.press("apply:1"))
        assert "gmail:1" not in program.telegram.buttons()
        assert "@acme.example" not in program.telegram.last and full.url in program.telegram.last
        program.run(lambda: program.telegram.write("/search"))  # The page is still empty.
    program.run(program.press("gmail:1", program.telegram.last_id))
    assert program.google.drafts == []

    program.listings.jobs = (full, *program.listings.jobs[1:])
    program.run(lambda: program.telegram.write("/search"))
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    assert [message["To"] for message in program.google.drafts] == ["jobs@acme.example"]


@pytest.mark.parametrize("between", ["", "How to apply\n", "We look forward to meeting you.\n"])
def test_an_address_below_a_heading_for_others_is_never_offered(program, between) -> None:
    text = "Python and SQL. Internship in Warsaw.\n{}\n{}Send your CV to jobs@acme.example."
    first, *others = program.listings.jobs
    for_others = first.model_copy(
        update={"description": text.format("For the London office:", between)}
    )
    second = others[0].model_copy(update={"description": text.format("Warsaw office", between)})
    program.listings.jobs = (for_others, second, *others[1:])
    program.run(program.press("apply:1"))
    assert "gmail:1" not in program.telegram.buttons()
    assert "jobs@acme.example" not in program.telegram.last
    program.run(program.press("apply:2"))
    assert "gmail:2" in program.telegram.buttons()
    assert "Warsaw office" in program.telegram.last, "the student sees for whom the address is"


@pytest.mark.parametrize("has_preview", [True, False])
@pytest.mark.parametrize(
    ("instruction", "address"),
    [
        ("Send your CV to new@acme.example", "new@acme.example"),
        ("Please apply through our website only.", None),
        ("", None),
        # The same address, and other tasks: that is for the student to read again too.
        ("Java. Send your CV to jobs@acme.example", "jobs@acme.example"),
    ],
)
def test_new_instructions_of_the_company_replace_the_old_ones(
    program, instruction, address, has_preview
) -> None:
    """The company edits its page after the offer, and the next search reads that."""
    if has_preview:
        old = program.prepare()
    else:
        program.run()
        old = 0
    edited = program.listings.jobs[0].model_copy(update={"description": instruction})
    program.listings.jobs = (edited, *program.listings.jobs[1:])
    program.run(lambda: program.telegram.write("/search"))
    program.run(program.press("gmail:1" if has_preview else "apply:1", old))
    assert program.google.drafts == [], "the old button creates nothing"
    assert "has changed this listing" in program.telegram.last
    new = program.telegram.last_id
    if address is None:
        assert "gmail:1" not in program.telegram.buttons()
        assert "@acme.example" not in program.telegram.last
        assert edited.url in program.telegram.last
        return
    assert f"To: {address}" in program.telegram.last
    if has_preview:
        program.run(program.press("gmail:1", old))
        assert program.google.drafts == []
    program.run(program.press("gmail:1", new))
    assert [message["To"] for message in program.google.drafts] == [address]
    assert "changed or closed" not in program.telegram.last, "it was read after the change"


@pytest.mark.parametrize("has_copy", [True, False])
def test_a_listing_that_the_company_took_down_gets_no_draft(program, make_job, has_copy) -> None:
    """A copy on another site proves nothing."""
    preview = program.prepare()
    copy = make_job(source="adzuna", provider_id="adzuna:5", url="https://example.org/copy")
    program.store.add_search_results([copy] if has_copy else [], [("greenhouse", "Acme")])
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == []
    assert "gmail:1" not in program.telegram.buttons()


@pytest.mark.parametrize("is_closed", [True, False])
def test_what_changes_at_the_moment_of_the_press_is_noticed(
    program, monkeypatch, is_closed
) -> None:
    """Another program ends its search after the last check and before the claim."""
    preview = program.prepare()
    claim = program.store.claim_draft
    edited = program.listings.jobs[0].model_copy(
        update={"description": "Send your CV to new@acme.example"}
    )

    def search_then_claim(*args, **kwargs):
        monkeypatch.setattr(program.store, "claim_draft", claim)
        found = [] if is_closed else [edited]
        program.store.add_search_results(found, [("greenhouse", "Acme")])
        return claim(*args, **kwargs)

    monkeypatch.setattr(program.store, "claim_draft", search_then_claim)
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == []
    if is_closed:
        assert "gmail:1" not in program.telegram.buttons()
    else:
        assert "To: new@acme.example" in program.telegram.last, "not what the check had read"


def test_what_changes_while_the_preview_is_built_is_noticed(program, monkeypatch) -> None:
    """Another program ends its search when the text was read and the preview is not stored yet."""
    save = program.store.save_draft
    edited = program.listings.jobs[0].model_copy(
        update={"description": "Python and SQL, ten hours. Send your CV to jobs@acme.example"}
    )

    def search_then_save(*args, **kwargs):
        monkeypatch.setattr(program.store, "save_draft", save)
        program.store.add_search_results([edited], [("greenhouse", "Acme")])
        return save(*args, **kwargs)

    monkeypatch.setattr(program.store, "save_draft", search_then_save)
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == [], "the preview was of the older text"
    assert "has changed this listing" in program.telegram.last
    program.run(program.press("gmail:1", program.telegram.last_id))
    assert len(program.google.drafts) == 1


@pytest.mark.parametrize("is_closed", [True, False])
def test_a_draft_that_the_company_overtook_is_said(program, is_closed) -> None:
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    assert "changed or closed" not in program.telegram.last
    edited = program.listings.jobs[0].model_copy(update={"description": "Apply on our website"})
    found = [] if is_closed else [edited]
    program.store.add_search_results(found, [("greenhouse", "Acme")])
    program.run(program.press("apply:1"))
    assert len(program.google.drafts) == 1
    assert "changed or closed" in program.telegram.last


def test_a_recipient_that_was_changed_in_the_database_is_not_used(program) -> None:
    preview = program.prepare()
    with program.store._db as db:
        db.execute("UPDATE drafts SET recipient = 'other@example.com'")
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == [] and "other@example.com" not in program.telegram.last
    program.run(program.press("gmail:1", program.telegram.last_id))
    assert [message["To"] for message in program.google.drafts] == ["jobs@acme.example"]


# --- After the draft ---


def test_a_draft_is_no_application(program) -> None:
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    assert program.google.asked == ["token", "profile", "create", "read"]
    assert program.store.job(1).status == "offered" and program.store.sent_applications() == []
    assert "has NOT been sent" in program.telegram.last
    links = [button["url"] for row in program.telegram.keyboard() for button in row
             if "url" in button]  # fmt: skip
    assert links == ["https://mail.google.com/mail/#drafts?compose=m1", "https://example.com/1"]

    program.run(program.press("manual:1"))
    assert program.store.job(1).status == "applied"
    assert "https://example.com/1" in program.telegram.last
    assert len(program.google.drafts) == 1


def test_there_is_one_draft_for_a_listing(program) -> None:
    """Whatever is pressed afterwards, and however often the program starts."""
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    for action in ("apply:1", "gmail:1", "send:1", "cancel:1", "apply:1", "gmail:1"):
        for message in (preview, program.telegram.last_id):
            program.run(program.press(action, message))
    reply = {"message_id": preview}
    program.run(lambda: program.telegram.write("shorter", reply_to_message=reply))
    assert len(program.google.drafts) == 1 and program.store.draft(1).status == "created"


def test_a_listing_without_an_address_gets_its_own_page(program) -> None:
    program.run(program.press("apply:3"))
    assert program.telegram.buttons() == ["manual:3"]
    assert "https://example.com/3" in program.telegram.last
    program.run(program.press("gmail:3"), program.press("send:3"), program.press("cv:3"))
    assert program.google.asked == [] and program.telegram.files == []


@pytest.mark.parametrize(
    "change",
    ["closed_at = '2026-12-20T10:00:00+00:00'", "closes_on = '2020-01-01'",
     "seen_at = '2020-01-01 10:00:00'"],
)  # fmt: skip
def test_a_listing_that_closed_after_the_preview_gets_no_draft(program, change: str) -> None:
    preview = program.prepare()
    program.listings.jobs = ()
    with program.store._db as db:
        db.execute(f"UPDATE jobs SET {change} WHERE id = 1")
    program.run(program.press("gmail:1", preview), run_at="off")
    assert program.google.asked == [] and "gmail:1" not in program.telegram.buttons()
    assert "https://example.com/1" in program.telegram.last, "the student can look"


def test_a_button_of_an_older_version_only_shows_a_new_preview(program) -> None:
    """There, the same button sent the email. Its approval stands in the database of that time."""
    preview = program.prepare()
    with program.store._db as db:
        db.execute("UPDATE drafts SET content_hash = 'real:' || content_hash")
    program.run(program.press("send:1", preview))
    assert program.google.asked == []
    assert "gmail:1" in program.telegram.buttons() and program.telegram.last_id > preview


def test_another_gmail_account_gets_no_draft(program) -> None:
    preview = program.prepare()
    program.google.account = "old@example.com"
    program.run(program.press("gmail:1", preview))
    assert program.google.asked == ["token", "profile"] and program.google.drafts == []
    assert "internship-agent gmail status" in program.telegram.last
    assert "old@" not in str(program.telegram.sent)
    draft = program.store.draft(1)
    assert (draft.status, program.store.job(1).status) == ("failed", "offered")
    program.google.account = "alex@example.com"
    program.run(program.press("gmail:1", preview))
    assert len(program.google.drafts) == 1


@pytest.mark.parametrize("cause", ["changed", "unread"])
def test_the_warning_about_a_draft_stays(program, cause) -> None:
    """However often it is opened again, also after a new start. It never makes a second draft."""
    preview = program.prepare()
    other = httpx.Response(200, json={"message": {"raw": as_raw(EmailMessage())}})
    program.google.instead["read"] = other if cause == "changed" else httpx.Response(500)
    program.run(program.press("gmail:1", preview))
    warning = "could not confirm"
    assert warning in program.telegram.last
    program.google.instead.clear()
    reply = {"message_id": preview}
    for step in (
        program.press("apply:1"),
        program.press("gmail:1", preview),
        lambda: program.telegram.write("shorter", reply_to_message=reply),
    ):
        program.run(step)
        assert warning in program.telegram.last
    assert len(program.google.drafts) == 1 and not program.store.draft(1).is_confirmed


def test_a_good_draft_has_no_warning(program) -> None:
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    program.run(program.press("apply:1"))
    assert "⚠️" not in program.telegram.last and program.store.draft(1).is_confirmed


def test_the_link_to_the_draft_names_no_account(program) -> None:
    preview = program.prepare()
    program.run(program.press("gmail:1", preview))
    assert "account for applications" in program.telegram.last
    assert "alex@example.com" not in str(program.telegram.sent)


def test_a_lost_answer_is_asked_about_and_never_repeated(program) -> None:
    preview = program.prepare()
    program.google.instead["create"] = httpx.ReadTimeout("slow")
    program.run(program.press("gmail:1", preview))
    assert program.telegram.buttons() == ["indrafts:1", "notindrafts:1"]
    program.google.instead.clear()
    program.run(program.press("gmail:1", preview), program.press("apply:1"))
    assert program.google.asked.count("create") == 1 and program.google.drafts == []
    program.run(program.press("indrafts:1"))
    assert program.store.draft(1).status == "created"
    program.run(program.press("gmail:1", preview))
    assert program.google.drafts == []


def test_a_sign_in_that_ended_is_said_without_details(program) -> None:
    preview = program.prepare()
    program.google.instead["token"] = httpx.Response(400, json={"error": "invalid_grant"})
    program.run(program.press("gmail:1", preview))
    assert "internship-agent gmail on" in program.telegram.last
    program.google.instead.clear()
    program.run(program.press("gmail:1", preview))
    assert len(program.google.drafts) == 1, "after a new sign-in, the same button works"


# --- Looking at everything first ---


def test_the_cv_can_be_opened_before_the_yes(program) -> None:
    """The bytes that are shown are the bytes in the draft. They go to the owner only."""
    content = program.cv.read_bytes()
    size = f"CV.pdf ({round(len(content) / 1024)} KB)"
    preview = program.prepare()
    for part in ("jobs@acme.example", size, "https://example.com/1"):
        assert part in program.telegram.last
    assert program.telegram.files == [], "the file is not shown without being asked for"
    program.run(program.press("cv:1", preview))
    assert program.telegram.files == [(OWNER, "CV_Alex_Example.pdf", content)]
    assert program.google.drafts == [] and program.store.draft(1).status == "draft"
    program.run(program.press("gmail:1", preview))
    ((attached,),) = [list(message.iter_attachments()) for message in program.google.drafts]
    assert attached.get_content() == program.telegram.files[0][2]


def test_a_cv_that_changed_is_not_shown_as_the_old_one(program, cv_pdf) -> None:
    preview = program.prepare()
    another = cv_pdf(skills=["Python", "SQL", "Git"])
    program.cv.write_bytes(another)
    program.run(program.press("cv:1", preview))
    assert program.telegram.files == []
    new = program.telegram.last_id
    assert new != preview and "gmail:1" in program.telegram.buttons()
    program.run(program.press("gmail:1", preview), program.press("cv:1", preview))
    assert program.google.drafts == [] and program.telegram.files == []
    program.run(program.press("cv:1", new))
    assert program.telegram.files[0][2] == another


def test_the_cv_can_still_be_opened_after_a_test(program) -> None:
    program.run(program.press("apply:1"), is_test=True)
    preview = program.telegram.last_id
    program.run(program.press("gmail:1", preview), program.press("cv:1", preview), is_test=True)
    assert (program.saved, len(program.telegram.files)) == (1, 1)


def test_a_missing_cv_is_said_and_nothing_is_shown(program) -> None:
    preview = program.prepare()
    program.cv.unlink()
    program.run(program.press("cv:1", preview))
    assert program.telegram.files == [] and "cv.pdf" in program.telegram.last


# --- What Telegram gets to know ---


def test_telegram_gets_no_contact_details_and_no_keys(program, profile, caplog) -> None:
    caplog.set_level(logging.DEBUG, "internship_agent")
    preview = program.prepare()
    program.run(program.press("gmail:1", preview), program.press("gmail:1", preview))
    (draft,) = program.google.drafts
    letter = draft.get_body(("plain",)).get_content()
    said = " ".join(str(message) for message in program.telegram.sent)
    for detail in (profile.name, profile.email, profile.phone):
        assert detail in letter and detail not in said
    for secret in (REFRESH, ACCESS, CLIENT["client_secret"]):
        assert secret not in said + caplog.text


def test_the_folders_of_this_computer_stay_on_it(program, tmp_path: Path) -> None:
    """The name of the user's folder is often the name of the person."""
    program.run(program.press("apply:1"), is_test=True)
    program.run(program.press("gmail:1", program.telegram.last_id), is_test=True)
    assert "outbox/" in program.telegram.last
    program.run(program.press("apply:1"), is_test=True)
    program.outbox.rename(tmp_path / "gone")
    program.outbox.write_text("a file where the folder should be")
    program.run(program.press("gmail:1", program.telegram.last_id), is_test=True)
    assert "Could not create" in program.telegram.last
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
