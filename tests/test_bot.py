import email
import email.policy
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from internship_agent.bot import Bot
from internship_agent.cv import CvDetails
from internship_agent.cv_files import CvFiles, plan_cv
from internship_agent.drafts import DraftError, FileDrafts, GmailDraft, OutcomeUnknown
from internship_agent.errors import AssistantError, BudgetExhausted
from internship_agent.message import recipients_in
from internship_agent.models import Decision, Letter
from internship_agent.rules import RuleAssistant
from internship_agent.telegram import Event, TelegramError

_LISTING = "Python and SQL. Send your CV to jobs@acme.example"


class Chat:
    def __init__(self) -> None:
        self.messages: list[tuple[str, list]] = []

    def send(self, html, keyboard=None) -> int:
        self.messages.append((html, keyboard or []))
        return len(self.messages)

    def remove_buttons(self, message_id) -> None: ...

    @property
    def last(self) -> str:
        return self.messages[-1][0]

    def actions(self) -> list[str]:
        return [button.action for row in self.messages[-1][1] for button in row if button.action]


class Drafts:
    """Gmail as the bot sees it. `made` are the drafts in it."""

    is_test = False

    def __init__(self) -> None:
        self.made: list = []
        self.error: Exception | None = None
        self.is_confirmed = True

    def create(self, message) -> GmailDraft:
        if self.error:
            raise self.error
        assert not recipients_in(message)
        self.made.append(message)
        number = len(self.made)
        return GmailDraft(f"draft{number}", f"message{number}", self.is_confirmed)


class Writer:
    def __init__(self) -> None:
        self.error: AssistantError | None = None
        self.languages: list[str] = []

    def write_letter(self, job, profile, language, previous=None, request=""):
        self.languages.append(language)
        if self.error:
            raise self.error
        first = f"Changed: {request}" if previous else "First version"
        return Letter(subject=f"Hello {job.company}", body=f"{first}. About {job.title}.")


def draft_buttons(job_id: int) -> list[str]:
    return [f"cv:{job_id}", f"gmail:{job_id}", f"cancel:{job_id}", f"manual:{job_id}"]


@pytest.fixture
def world(store, profile, cvs, make_job, make_assessment):
    class World:
        chat, drafts, writer = Chat(), Drafts(), Writer()

        def __init__(self) -> None:
            self.store = store
            self.bot = self.make_bot(self.drafts)

        def make_bot(self, drafts) -> Bot:
            return Bot(
                self.chat, store, profile, self.writer, drafts, cvs, lambda: None, run_at="08:00"
            )

        def offer(self, listing_language="en", **changes) -> int:
            values = {"source": "greenhouse", "description": _LISTING} | changes
            store.add_job(make_job(**values))
            job_id = store.jobs("new")[0].id
            store.save_evaluation(
                job_id,
                make_assessment(listing_language=listing_language),
                Decision(keep=True, score=80, commute_minutes=25, commute_is_exact=True),
            )
            self.bot.offer(store.job(job_id))
            store.set_status(job_id, "offered")
            return job_id

        def press(self, action: str, message_id: int | None = None) -> None:
            self.bot.handle(Event(message_id or len(self.chat.messages), action=action))

    return World()


def test_no_draft_exists_before_the_student_asks_for_it(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert world.drafts.made == []
    for part in ("To: <b>empty</b>", "Hello", "First version", "CV.pdf"):
        assert part in world.chat.last
    assert "jobs@acme.example" not in world.chat.last, "the student looks it up in the listing"
    assert world.chat.actions() == draft_buttons(job_id)


def test_the_draft_is_exactly_the_preview(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = world.chat.last
    world.press(f"gmail:{job_id}")
    (message,) = world.drafts.made
    assert not recipients_in(message)
    letter, _, signature = message.get_body(("plain",)).get_content().partition("Best regards,\n")
    assert letter.strip() in preview
    assert signature.split("\n")[0] == "Alex Example"
    assert [a.get_filename() for a in message.iter_attachments()] == ["CV_Alex_Example.pdf"]
    assert world.store.job(job_id).status == "offered", "a draft is no application"
    assert world.store.draft(job_id).status == "created"


def test_a_yes_to_one_application_is_no_yes_to_another(world) -> None:
    """Each application needs its own press, also when several previews are open."""
    first, second = (world.offer(url=f"https://example.com/{n}", title=f"Intern {n}") for n in "12")
    world.press(f"apply:{first}")
    preview_of_first = len(world.chat.messages)
    world.press(f"apply:{second}")
    preview_of_second = len(world.chat.messages)
    world.press(f"gmail:{first}", preview_of_first)
    assert len(world.drafts.made) == 1
    assert [world.store.draft(one).status for one in (first, second)] == ["created", "draft"]
    world.press(f"gmail:{second}", preview_of_first)  # The button belongs to the first one.
    assert len(world.drafts.made) == 1
    world.press(f"gmail:{second}", preview_of_second)
    assert len(world.drafts.made) == 2


def test_the_same_email_for_two_listings_needs_two_approvals(world) -> None:
    """What a press agrees to names the listing, even when nothing in the email tells them apart."""
    first, second = (world.offer(url=f"https://example.com/{n}", title="Intern") for n in "12")
    for job_id in (first, second):
        world.press(f"apply:{job_id}")
    one, other = (world.store.draft(job_id) for job_id in (first, second))
    assert one.letter == other.letter
    assert one.approval != other.approval


def test_a_double_tap_makes_one_draft(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.press(f"gmail:{job_id}", preview)
    world.press(f"gmail:{job_id}", preview)
    assert len(world.drafts.made) == 1
    assert "has NOT been sent" in world.chat.last, "where the one draft is"


def test_reply_rewrites_the_letter_and_retires_the_old_preview(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    old_preview = len(world.chat.messages)
    world.bot.handle(Event(message_id=99, text="shorter", reply_to=old_preview))
    new_preview = len(world.chat.messages)
    assert "Changed: shorter" in world.chat.last

    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == []
    world.press(f"gmail:{job_id}", new_preview)
    assert "Changed: shorter" in world.drafts.made[0].get_body(("plain",)).get_content()


def test_cancelled_preview_cannot_be_sent(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.press(f"cancel:{job_id}", preview)
    world.press(f"gmail:{job_id}", preview)
    assert world.drafts.made == []


def test_a_draft_that_failed_can_be_tried_again(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.drafts.error = DraftError("connection")
    world.press(f"gmail:{job_id}", preview)
    assert "could not be reached" in world.chat.last
    world.drafts.error = None
    world.press(f"gmail:{job_id}", preview)
    assert len(world.drafts.made) == 1


def test_an_interrupted_draft_is_never_repeated(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.store.set_draft_status(job_id, "creating")  # the program was closed at this moment
    world.press(f"gmail:{job_id}", preview)
    assert world.drafts.made == []
    assert "Check Drafts in Gmail" in world.chat.last


@pytest.fixture
def unclear(world):
    """A job whose draft was lost track of, and the number of its preview."""
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.drafts.error = OutcomeUnknown("TimeoutError")
    world.press(f"gmail:{job_id}", preview)
    world.drafts.error = None
    return job_id, preview


def test_a_draft_that_may_exist_is_never_created_again_by_itself(world, unclear) -> None:
    job_id, preview = unclear
    assert "Python Intern" in world.chat.last and "https://example.com/1" in world.chat.last
    assert world.chat.actions() == [f"indrafts:{job_id}", f"notindrafts:{job_id}"]
    for name in ("gmail", "apply", "skip", "cancel", "send"):
        world.press(f"{name}:{job_id}", preview)
    world.bot.handle(Event(message_id=99, text="shorter", reply_to=preview))
    world.bot.ask_about_unclear()
    assert world.drafts.made == []
    assert world.store.draft(job_id).status == "unclear"
    assert world.store.job(job_id).status == "offered"


def test_the_student_finds_the_draft_in_gmail(world, unclear) -> None:
    job_id, preview = unclear
    world.press(f"indrafts:{job_id}")
    assert "has NOT been sent" in world.chat.last
    assert "Check the fields for recipients and every line" in world.chat.last
    assert world.store.job(job_id).status == "offered"
    assert world.store.draft(job_id).status == "created"
    world.press(f"notindrafts:{job_id}", preview)
    assert "already handled" in world.chat.last
    world.press(f"gmail:{job_id}", preview)
    assert world.drafts.made == [], "there is one already"


def test_a_draft_that_is_not_there_needs_a_new_preview_and_a_new_press(world, unclear) -> None:
    job_id, old_preview = unclear
    world.press(f"notindrafts:{job_id}")
    assert world.drafts.made == [], "only its own button creates it"
    assert world.chat.actions() == draft_buttons(job_id)
    new_preview = len(world.chat.messages)
    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == []
    world.press(f"gmail:{job_id}", new_preview)
    world.press(f"gmail:{job_id}", new_preview)
    assert len(world.drafts.made) == 1


@pytest.mark.parametrize("name", ["insent", "notsent", "indrafts", "notindrafts"])
def test_only_an_unclear_draft_can_be_settled(world, name: str) -> None:
    job_id = world.offer()
    world.press(f"{name}:{job_id}")
    world.press(f"apply:{job_id}")
    world.press(f"{name}:{job_id}")
    assert "already handled" in world.chat.last
    assert world.store.job(job_id).status == "offered"


def test_the_start_asks_about_an_interrupted_draft(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.store.set_draft_status(job_id, "creating")  # the program was closed at this moment
    for _ in range(2):
        world.bot = world.make_bot(world.drafts)
        world.bot.ask_about_unclear()
        assert world.chat.actions() == [f"indrafts:{job_id}", f"notindrafts:{job_id}"]
    world.press(f"indrafts:{job_id}")
    count = len(world.chat.messages)
    world.bot.ask_about_unclear()
    assert len(world.chat.messages) == count, "answered"


def test_one_question_that_fails_does_not_repeat_or_hold_up_the_others(world, monkeypatch) -> None:
    titles = ["Data Intern", "Web Intern", "Cloud Intern"]
    jobs = [world.offer(title=title, url=f"https://example.com/{title}") for title in titles]
    for job_id in jobs:
        world.press(f"apply:{job_id}")
        world.store.set_draft_status(job_id, "creating")
    send, tried = world.chat.send, []

    def refuse_the_second(html, keyboard=None) -> int:
        tried.append(next(title for title in titles if title in html))
        if tried[-1] == titles[1]:
            raise TelegramError("Bad Request")
        return send(html, keyboard)

    monkeypatch.setattr(world.chat, "send", refuse_the_second)
    for _ in range(2):
        with pytest.raises(TelegramError):
            world.bot.ask_about_unclear()
    assert tried == [*titles, titles[1]], "only the one that is missing is tried again"


def test_a_draft_that_is_interrupted_again_is_asked_about_again(world, unclear) -> None:
    job_id, _ = unclear
    world.press(f"notindrafts:{job_id}")
    world.store.set_draft_status(job_id, "creating")
    count = len(world.chat.messages)
    world.bot.ask_about_unclear()
    world.bot.ask_about_unclear()
    assert len(world.chat.messages) == count + 1


def test_a_trial_file_that_cannot_be_saved_is_a_failure(world, tmp_path: Path) -> None:
    (tmp_path / "outbox").write_text("a file, not a folder")
    world.bot = world.make_bot(FileDrafts(tmp_path / "outbox"))
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    assert "Could not create" in world.chat.last
    assert world.store.draft(job_id).status == "failed"


@pytest.mark.parametrize("text", ["Python and SQL.", "Data protection: iod@example.com"])
def test_a_listing_that_does_not_say_how_to_apply_still_gets_a_draft(world, text: str) -> None:
    """The student is told to look first, and can apply on the page as well."""
    job_id = world.offer(description=text)
    world.press(f"apply:{job_id}")
    assert world.chat.actions() == draft_buttons(job_id)
    assert "the listing does not say it clearly" in world.chat.last
    assert "If it has a form, apply there" in world.chat.last
    assert "@example.com" not in world.chat.last
    world.press(f"gmail:{job_id}")
    assert len(world.drafts.made) == 1
    world.press(f"manual:{job_id}")
    assert world.store.job(job_id).status == "applied"


def test_everything_that_the_student_needs_stands_in_the_preview(world) -> None:
    text = "SQL <b>daily</b>. Please send your CV & transcript to jobs@acme.example. Good luck!"
    job_id = world.offer(description=text, location="Warszawa, Wola")
    world.press(f"apply:{job_id}")
    title, place, link, _, way, how, to, subject, cv = world.chat.last.splitlines()[:9]
    assert title == "<b>Python Intern</b>, Acme" and place == "📍 Warszawa, Wola"
    assert link == '<a href="https://example.com/1">Open the official listing</a>'
    assert way.startswith("<b>") and how.startswith("How to apply: by email.")
    assert to.startswith("To: <b>empty</b>. InternOS never fills in a recipient.")
    assert subject == "Subject: Hello Acme"
    assert cv.startswith("Chosen CV: CV.pdf (") and cv.endswith(" KB), your own file")
    # And it is said again when the draft is there.
    world.press(f"gmail:{job_id}")
    for part in ("The field for the recipient is empty", "Open the official listing", how):
        assert part in world.chat.last
    assert "transcript" not in world.drafts.made[0].as_string(), "the email quotes no listing"


def test_a_copy_of_a_listing_is_not_called_official(world) -> None:
    job_id = world.offer(source="adzuna")
    world.press(f"apply:{job_id}")
    assert "not the company's own page" in world.chat.last
    assert "Open the official listing" not in world.chat.last
    assert "the listing does not say it clearly" in world.chat.last, "a copy proves nothing"


@pytest.mark.parametrize(
    "text",
    [
        "Apply through our portal, for more information contact info@acme.example.",
        "Apply online only, for more information contact careers@acme.example.",
        "Send your CV to jobs@acme.example. Applications are accepted only through our portal.",
    ],
)
def test_a_company_that_takes_applications_only_on_its_page_gets_no_draft(world, text) -> None:
    """The letter can still go into the form there."""
    job_id = world.offer(description=text)
    world.press(f"apply:{job_id}")
    assert world.chat.actions() == [f"manual:{job_id}"], "no button for a draft"
    assert "https://example.com/1" in world.chat.last and "@acme" not in world.chat.last
    for part in ("only on the company's page", "there will be no Gmail draft", "First version",
                 "Chosen CV: CV.pdf"):  # fmt: skip
        assert part in world.chat.last
    world.press(f"gmail:{job_id}")
    assert world.drafts.made == []


def test_test_mode_saves_the_draft(world, tmp_path: Path) -> None:
    world.bot = world.make_bot(FileDrafts(tmp_path / "outbox"))
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    (saved,) = (tmp_path / "outbox").glob("*.eml")
    message = email.message_from_bytes(saved.read_bytes(), policy=email.policy.default)
    assert not recipients_in(message)
    assert "there is no draft in Gmail" in world.chat.last
    assert world.store.job(job_id).status == "offered"


def test_a_missing_cv_stops_the_draft(world, cv: Path) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    cv.unlink()
    world.press(f"gmail:{job_id}")
    assert world.drafts.made == []
    assert "CV not found: cv.pdf" in world.chat.last, "not where it is on this computer"


def test_listing_text_cannot_inject_markup(world) -> None:
    world.offer(title="Intern <b>&</b>", url='https://example.com/"><b>x')
    assert "Intern &lt;b&gt;&amp;&lt;/b&gt;" in world.chat.last
    assert '"><b>x' not in world.chat.last


def test_polish_letter_only_with_good_polish(world, profile) -> None:
    job_id = world.offer(listing_language="pl")
    world.press(f"apply:{job_id}")
    profile.languages["pl"] = "B2"
    world.press(f"apply:{job_id}")
    assert world.writer.languages == ["en", "pl"]


def test_skip_and_unknown_buttons(world) -> None:
    job_id = world.offer()
    world.press(f"skip:{job_id}")
    assert world.store.job(job_id).status == "skipped"
    world.press(f"apply:{job_id}")
    assert "already handled" in world.chat.last
    for junk in ("apply:999", "apply:", "nonsense", "gmail:x"):
        world.press(junk)


def test_letter_error_is_shown(world) -> None:
    world.writer.error = AssistantError("rate limit")
    world.press(f"apply:{world.offer()}")
    assert "rate limit" in world.chat.last


def test_status_command(world) -> None:
    world.offer()
    world.bot.handle(Event(message_id=5, text="/durum"))
    assert "Waiting: 1" in world.chat.last


def test_skipping_closes_a_preview_that_is_still_open(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.press(f"skip:{job_id}", 1)
    world.press(f"gmail:{job_id}", preview)
    assert world.drafts.made == []
    assert "already handled" in world.chat.last

    world.bot.handle(Event(message_id=99, text="shorter", reply_to=preview))
    assert "already handled" in world.chat.last, "a reply cannot open it again either"
    assert world.store.job(job_id).status == "skipped"


@pytest.mark.parametrize("status", ["new", "rejected", "skipped", "applied"])
def test_only_an_offered_job_gets_a_draft(world, status) -> None:
    """Also covers databases written before skipping closed the draft."""
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.store.set_status(job_id, status)
    world.press(f"gmail:{job_id}")
    assert world.drafts.made == []
    assert world.store.draft(job_id).status == "draft"


def test_apply_after_an_interrupted_draft_does_not_start_again(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.store.set_draft_status(job_id, "creating")  # the program was closed at this moment
    world.press(f"apply:{job_id}", 1)
    assert "Check Drafts in Gmail" in world.chat.last
    for press in (f"gmail:{job_id}", f"cancel:{job_id}", f"gmail:{job_id}"):
        world.press(press, preview)
    assert world.drafts.made == []


def test_cancel_on_an_old_preview_keeps_the_new_one(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    old_preview = len(world.chat.messages)
    world.bot.handle(Event(message_id=99, text="shorter", reply_to=old_preview))
    new_preview = len(world.chat.messages)
    world.press(f"cancel:{job_id}", old_preview)
    world.press(f"gmail:{job_id}", new_preview)
    assert len(world.drafts.made) == 1


def sent_files(message) -> list[bytes]:
    return [file.get_content() for file in message.iter_attachments()]


def test_changed_cv_needs_a_new_preview(world, cv: Path, cv_pdf) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    old_preview = len(world.chat.messages)
    new_version = cv_pdf(skills=["Python", "SQL", "Git"])
    cv.write_bytes(new_version)

    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == []
    assert "No draft was created" in world.chat.messages[-2][0]
    assert world.chat.actions() == draft_buttons(job_id)
    assert "First version" in world.chat.last, "the letter is not written again"
    assert len(world.writer.languages) == 1

    new_preview = len(world.chat.messages)
    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == [], "the old button stays closed"
    world.press(f"gmail:{job_id}", new_preview)
    (message,) = world.drafts.made
    assert sent_files(message) == [new_version]


def test_changed_profile_needs_a_new_preview(world, profile, cv: Path, cv_pdf) -> None:
    """The signature comes from the profile, which can be edited between two starts."""
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    old_preview = len(world.chat.messages)
    profile.phone = "+48 111 111 111"
    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == []
    assert "not those of your profile: phone" in world.chat.last, "the CV has the old number"
    cv.write_bytes(cv_pdf())
    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == []
    assert "your details" in world.chat.messages[-2][0]
    assert not any("111 111" in text for text, *_ in world.chat.messages), "not for Telegram"
    world.press(f"gmail:{job_id}")
    assert "+48 111 111 111" in world.drafts.made[0].get_body(("plain",)).get_content()


@pytest.mark.parametrize(
    ("changes", "part"),
    [
        ({"email": "old.alex@example.com"}, "email"),
        ({"email": "old@example.org"}, "another email address"),
        ({"phone": "+48 999 999 999"}, "phone"),
        ({"name": "Kim Other"}, "name"),
    ],
)
def test_a_cv_with_other_contact_details_makes_no_draft(
    world, cv: Path, cv_pdf, changes, part
) -> None:
    good = cv.read_bytes()
    cv.write_bytes(cv_pdf(**changes))
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert "not those of your profile" in world.chat.last and part in world.chat.last
    assert world.chat.actions() == [] and world.writer.languages == []
    assert not any(value in world.chat.last for value in changes.values()), "only what it is"
    cv.write_bytes(good)
    world.press(f"apply:{job_id}", 1)
    preview = len(world.chat.messages)
    cv.write_bytes(cv_pdf(**changes))
    world.press(f"gmail:{job_id}", preview)
    world.press(f"cv:{job_id}", preview)
    assert world.drafts.made == [] and "not those of your profile" in world.chat.last


@pytest.mark.parametrize("content", [b"PK\x03\x04 a Word file", b"%PDF-1.4 broken"])
def test_a_cv_that_is_no_readable_pdf_makes_no_draft(world, cv: Path, content: bytes) -> None:
    cv.write_bytes(content)
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert "does not open as a PDF" in world.chat.last and world.chat.actions() == []


def test_same_cv_saved_again_is_not_a_change(world, cv: Path) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    cv.write_bytes(cv.read_bytes())
    world.press(f"gmail:{job_id}")
    assert len(world.drafts.made) == 1


def test_a_cv_that_changes_at_the_press_does_not_reach_the_draft(
    world, cv: Path, monkeypatch
) -> None:
    original = cv.read_bytes()
    claim = world.store.claim_draft

    def change_then_claim(*args):
        cv.write_bytes(b"%PDF-1.4 changed at the last moment")
        return claim(*args)

    monkeypatch.setattr(world.store, "claim_draft", change_then_claim)
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    (message,) = world.drafts.made
    assert sent_files(message) == [original]


def test_changed_cv_after_a_failed_draft(world, cv: Path) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview = len(world.chat.messages)
    world.drafts.error = DraftError("connection")
    world.press(f"gmail:{job_id}", preview)
    world.drafts.error = None
    cv.write_bytes(b"%PDF-1.4 new version")
    world.press(f"gmail:{job_id}", preview)
    assert world.drafts.made == []


def test_no_letter_is_paid_for_without_a_cv(world, cv: Path) -> None:
    content = cv.read_bytes()
    cv.unlink()
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert "CV not found: cv.pdf" in world.chat.last, "not where it is on this computer"
    assert world.writer.languages == []
    cv.write_bytes(content)
    world.press(f"apply:{job_id}", 1)
    world.press(f"gmail:{job_id}")
    assert len(world.drafts.made) == 1


def test_a_form_letter_works_without_a_cv(world, cv: Path) -> None:
    cv.unlink()
    job_id = world.offer(description="Apply on our site")
    world.press(f"apply:{job_id}")
    assert "First version" in world.chat.last


def test_a_template_letter_is_offered_when_the_ai_cannot_write(world) -> None:
    job_id = world.offer()
    world.writer.error = BudgetExhausted("day")
    world.press(f"apply:{job_id}")
    assert "daily AI limit is reached" in world.chat.last
    assert "fixed template" in world.chat.last
    assert "I would like to apply for the Python Intern position" in world.chat.last
    assert world.drafts.made == [], "still no draft without a press"
    world.press(f"gmail:{job_id}")
    sent = world.drafts.made[0].get_body(("plain",)).get_content()
    assert "daily AI limit" not in sent, "the warning is for the student, not for the company"


def test_a_failed_revision_shows_the_unchanged_letter_again(world) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.writer.error = AssistantError("rate limit")
    world.bot.handle(Event(message_id=99, text="shorter", reply_to=len(world.chat.messages)))
    assert "was NOT changed: rate limit" in world.chat.last
    assert "First version" in world.chat.last
    assert world.chat.actions() == draft_buttons(job_id)
    world.press(f"gmail:{job_id}")
    assert "First version" in world.drafts.made[0].get_body(("plain",)).get_content()


def test_free_mode_says_that_the_letter_is_a_template(world, store, profile, cvs) -> None:
    job_id = world.offer()
    world.bot = Bot(
        world.chat, store, profile, RuleAssistant(), world.drafts, cvs, lambda: None, run_at="08:00"
    )
    world.press(f"apply:{job_id}")
    assert "This is a fixed template" in world.chat.last
    assert "⚠️" not in world.chat.last, "this is the normal way of working in free mode"


def test_usage_command(world, store, profile, cvs) -> None:
    world.bot = Bot(
        world.chat, store, profile, world.writer, world.drafts, cvs, lambda: None,
        run_at="08:00", usage=lambda: "Listings <read>: 1",
    )  # fmt: skip
    for command in ("/usage", "/kullanim", "/KULLANIM"):
        world.bot.handle(Event(message_id=5, text=command))
        assert world.chat.last == "Listings &lt;read&gt;: 1"


def test_card_says_when_only_the_rules_read_the_listing(world, store) -> None:
    job_id = world.offer()
    stored = store.job(job_id)
    assert "keywords" not in world.bot.card(stored)
    stored.decision.by_rules = True
    assert "Judged by keywords, not read by the AI" in world.bot.card(stored)


def test_status_counts_undecided_listings(world, store, make_job, make_assessment) -> None:
    store.add_job(make_job(title="Data Intern"))
    store.save_evaluation(1, make_assessment(), Decision(keep=False, score=40, by_rules=True))
    world.bot.handle(Event(message_id=5, text="/status"))
    assert "Not recommended, kept: 1" in world.chat.last


# --- After an application ---


def applied(world, **changes) -> int:
    """The student sent the draft by hand, and said so."""
    job_id = world.offer(**changes)
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    world.press(f"manual:{job_id}")
    return job_id


def test_an_answer_can_be_recognized_by_the_id_of_the_email(world) -> None:
    applied(world)
    (message,) = world.drafts.made
    (application,) = world.store.sent_applications()
    assert application.mail_id == message["Message-ID"]
    assert message["Message-ID"].endswith("@example.com>"), "not the name of this computer"


@pytest.mark.parametrize("kind", ["interview", "job_offer", "rejection", "unclear"])
def test_an_answer_only_asks_the_student(world, kind) -> None:
    job_id = applied(world, title="Intern <b>", company="A&B")
    world.bot.report_reply(kind, [world.store.job(job_id)])
    assert "Intern &lt;b&gt;" in world.chat.last and "A&amp;B" in world.chat.last
    assert "can be wrong" in world.chat.last
    assert world.chat.actions() == [
        f"interview:{job_id}", f"joboffer:{job_id}", f"rejection:{job_id}", f"noted:{job_id}",
    ]  # fmt: skip
    assert world.store.job(job_id).stage is None, "a guess changes nothing"


@pytest.mark.parametrize(
    ("button", "stage", "words"),
    [("interview", "interview", "Interview"), ("joboffer", "job_offer", "Job offer"),
     ("rejection", "rejection", "Rejection"), ("noted", None, "nothing was changed")],
)  # fmt: skip
def test_the_student_says_what_an_answer_means(world, button, stage, words) -> None:
    job_id = applied(world)
    world.store.add_reply("key", "interview", datetime.now(UTC), job_id, 1)
    world.press(f"{button}:{job_id}")
    assert world.store.job(job_id).stage == stage
    assert any(words in text for text, _ in world.chat.messages)
    states = world.store._db.execute("SELECT status FROM replies").fetchall()
    assert [row["status"] for row in states] == ["settled" if stage else "dismissed"]


def test_a_stage_can_be_corrected(world) -> None:
    job_id = applied(world)
    world.press(f"rejection:{job_id}")
    assert world.chat.actions() == [f"track:{job_id}"]
    world.press(f"track:{job_id}")
    assert "Rejection" in world.chat.last
    assert f"waiting:{job_id}" in world.chat.actions()
    world.press(f"waiting:{job_id}")
    assert world.store.job(job_id).stage is None
    assert "Waiting for an answer" in world.chat.last


def test_a_confirmation_asks_nothing(world) -> None:
    job_id = applied(world)
    world.bot.report_reply("received", [world.store.job(job_id)])
    assert world.chat.actions() == [f"track:{job_id}"]


def test_an_email_that_did_not_arrive_is_no_answer(world) -> None:
    job_id = applied(world)
    world.bot.report_reply("undelivered", [world.store.job(job_id)])
    assert "did not arrive" in world.chat.last and "answer" not in world.chat.last
    assert world.chat.actions() == [f"noted:{job_id}"]


def test_an_answer_that_fits_two_applications_lets_the_student_choose(world) -> None:
    jobs = [
        applied(world, title=title, url=f"https://example.com/{title}")
        for title in ("Backend Intern", "Data Intern")
    ]
    world.bot.report_reply("interview", [world.store.job(job) for job in jobs])
    assert world.chat.actions() == [f"track:{job}" for job in jobs]


@pytest.mark.parametrize("command", ["/applications", "/basvurular", "/başvurular"])
def test_applications_can_be_updated_at_any_time(world, command) -> None:
    world.bot.handle(Event(1, text=command))
    assert "no applications yet" in world.chat.last
    done = applied(world, title="A Intern", url="https://example.com/a")
    waiting = applied(world, title="B Intern", url="https://example.com/b")
    world.press(f"rejection:{done}")
    world.bot.handle(Event(1, text=command))
    assert world.chat.actions() == [f"track:{waiting}", f"track:{done}"], "open ones first"


@pytest.mark.parametrize("button", ["track", "interview", "noted", "waiting"])
def test_only_an_application_has_a_stage(world, button) -> None:
    job_id = world.offer()
    world.press(f"{button}:{job_id}")
    assert "already handled" in world.chat.last
    assert world.store.job(job_id).stage is None


def test_the_status_says_how_applications_went(world) -> None:
    applied(world, title="A Intern", url="https://example.com/a")
    world.press("interview:1")
    world.bot.handle(Event(1, text="/status"))
    assert "Applied: 1" in world.chat.last and "Interview: 1" in world.chat.last


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({}, "Commute: 25 min\n"),
        ({"campus_minutes": 15}, "Commute: 25 min, 15 min from university\n"),
        ({"workplace": "hybrid"}, "Commute: 25 min, hybrid\n"),
        ({"workplace": "hybrid", "office_days": 2}, "hybrid: 2 days a week in the office\n"),
        ({"workplace": "remote"}, "Remote\n"),
    ],
)
def test_the_card_says_where_the_work_happens(world, store, changes, words: str) -> None:
    stored = store.job(world.offer())
    decision = stored.decision.model_copy(update=changes)
    assert words in world.bot.card(replace(stored, decision=decision))


def made_for(world, cvs, job_id: int, profile, **details):
    """A new version of the CV for one listing."""
    stored = world.store.job(job_id)
    plan = plan_cv(profile, CvDetails(**details), stored.job)
    return cvs.build(plan, stored, datetime(2027, 1, 4, tzinfo=UTC))


def attached(message) -> bytes:
    (file,) = message.iter_attachments()
    return file.get_content()


def test_the_cv_for_a_listing_goes_with_its_application(world, cvs, profile) -> None:
    job_id = world.offer()
    built = made_for(world, cvs, job_id, profile)
    world.press(f"apply:{job_id}")
    assert "CV.pdf (" in world.chat.last
    assert "CV version 1, made for this listing" in world.chat.last
    world.press(f"gmail:{job_id}")
    assert attached(world.drafts.made[0]) == built.path.read_bytes()
    assert [(use.cv_id, use.job_id) for use in world.store.cv_uses()] == [(1, job_id)]


def test_a_new_version_after_the_preview_is_shown_first(world, cvs, profile) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    made_for(world, cvs, job_id, profile)
    world.press(f"gmail:{job_id}")
    assert world.drafts.made == []
    assert "CV version 1, made for this listing" in world.chat.last
    world.press(f"gmail:{job_id}")
    assert len(world.drafts.made) == 1


def test_a_version_that_is_removed_at_the_press_stops_the_draft(
    world, cvs, profile, monkeypatch
) -> None:
    claim = world.store.claim_draft
    job_id = world.offer()
    built = made_for(world, cvs, job_id, profile)

    def remove_then_claim(*args):
        cvs.remove(built.version)  # `internship-agent cv remove`, in another window
        return claim(*args)

    monkeypatch.setattr(world.store, "claim_draft", remove_then_claim)
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    assert world.drafts.made == [], "nobody could tell later which CV the company got"
    monkeypatch.setattr(world.store, "claim_draft", claim)
    world.press(f"gmail:{job_id}")
    assert len(world.drafts.made) == 1, "the new preview has the student's own file"


def test_the_students_own_file_is_kept_as_it_is_in_the_draft(world, cvs, cv) -> None:
    first, second = world.offer(), world.offer(title="Other", url="https://example.com/2")
    original = cv.read_bytes()
    for job_id in (first, second):
        world.press(f"apply:{job_id}")
        assert "CV version" not in world.chat.last
        world.press(f"gmail:{job_id}")
    cv.write_bytes(b"%PDF-1.4 a later version")
    (version,) = world.store.cvs()
    assert (version.kind, version.job_id) == ("own", None), "one copy for both"
    assert cvs.path_of(version).read_bytes() == original
    assert {use.job_id for use in world.store.cv_uses()} == {first, second}


def test_a_damaged_copy_is_not_taken_for_what_is_in_the_draft(world, cvs, cv) -> None:
    kept = cvs.keep_own(cv.read_bytes())
    cvs.path_of(kept).write_bytes(b"something else")
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    (use,) = world.store.cv_uses()
    assert use.cv_id != kept.id
    assert cvs.path_of(world.store.cv(use.cv_id)).read_bytes() == cv.read_bytes()


def test_test_mode_uses_no_version_of_the_cv(world, tmp_path) -> None:
    world.bot = world.make_bot(FileDrafts(tmp_path / "outbox"))
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    assert world.store.cv_uses() == []


def test_there_is_no_draft_when_the_cv_cannot_be_kept(world, monkeypatch) -> None:
    def fail(*_: object) -> None:
        raise PermissionError("C:/private/cv")

    monkeypatch.setattr(CvFiles, "keep_own", fail)
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    world.press(f"gmail:{job_id}")
    assert world.drafts.made == []
    assert "no copy of the CV could be saved (PermissionError)" in world.chat.last
    monkeypatch.undo()
    world.press(f"gmail:{job_id}", world.store.draft(job_id).message_id)
    assert len(world.drafts.made) == 1


def test_a_letter_that_claims_too_much_is_marked(world, monkeypatch) -> None:
    def boast(*_: object) -> Letter:
        return Letter(subject="Python Intern", body="I have used Kubernetes and Python.")

    monkeypatch.setattr(world.writer, "write_letter", boast)
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert "your profile does not: Kubernetes. Do not use it" in world.chat.last
    assert f"gmail:{job_id}" in world.chat.actions(), "the student decides"


# --- Test mode and Gmail ---


@pytest.fixture
def outbox(tmp_path: Path):
    """Starts the program again in test mode, or with Gmail. The database and the chat stay."""

    class Outbox:
        def start(self, world, is_test: bool) -> None:
            world.bot = world.make_bot(FileDrafts(tmp_path / "outbox") if is_test else world.drafts)

        @property
        def saved(self) -> int:
            return len(list((tmp_path / "outbox").glob("*.eml")))

    return Outbox()


def test_the_preview_says_where_the_draft_goes(world, outbox) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert "into your Gmail" in world.chat.last and "Test mode" not in world.chat.last
    outbox.start(world, is_test=True)
    world.press(f"apply:{job_id}")
    assert "Test mode" in world.chat.last and "into your Gmail" not in world.chat.last


@pytest.mark.parametrize("pressed_in_test_mode", [0, 1, 2])
def test_a_button_from_test_mode_never_reaches_gmail(world, outbox, pressed_in_test_mode) -> None:
    outbox.start(world, is_test=True)
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    old_preview = len(world.chat.messages)
    for _ in range(pressed_in_test_mode):
        world.press(f"gmail:{job_id}", old_preview)
    saved = min(pressed_in_test_mode, 1)
    assert outbox.saved == saved, "a second press saves no second email"

    outbox.start(world, is_test=False)
    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == [], "it was only agreed to save a file"
    assert "No draft was created" in world.chat.messages[-2][0]
    assert "into your Gmail" in world.chat.last and "First version" in world.chat.last
    assert world.chat.actions() == draft_buttons(job_id)
    assert len(world.writer.languages) == 1, "the letter is not written again"
    new_preview = len(world.chat.messages)
    world.press(f"gmail:{job_id}", old_preview)
    outbox.start(world, is_test=False)
    world.press(f"gmail:{job_id}", old_preview)
    assert world.drafts.made == [], "the old button stays closed, also after another start"

    world.press(f"gmail:{job_id}", new_preview)
    world.press(f"gmail:{job_id}", new_preview)
    assert len(world.drafts.made) == 1
    assert outbox.saved == saved


def test_a_button_for_gmail_does_nothing_in_test_mode(world, outbox) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    old_preview = len(world.chat.messages)
    outbox.start(world, is_test=True)
    world.press(f"gmail:{job_id}", old_preview)
    assert outbox.saved == 0
    assert "Test mode" in world.chat.last
    world.press(f"gmail:{job_id}")
    assert (outbox.saved, world.drafts.made) == (1, [])


@pytest.mark.parametrize("is_test", [True, False])
def test_a_preview_that_did_not_name_the_mode_is_shown_again(world, outbox, is_test) -> None:
    """Letters of older versions say which email was shown, but not where it goes."""
    outbox.start(world, is_test)
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    ((approved,),) = world.store._db.execute("SELECT content_hash FROM drafts").fetchall()
    with world.store._db as db:
        db.execute("UPDATE drafts SET content_hash = ?", (approved.rpartition(":")[2],))
    world.press(f"gmail:{job_id}")
    assert (outbox.saved, world.drafts.made) == (0, [])
    assert "No draft was created" in world.chat.messages[-2][0]
    world.press(f"gmail:{job_id}")
    assert outbox.saved + len(world.drafts.made) == 1


# --- Files that would arrive empty or broken ---


def test_an_empty_cv_is_refused_before_a_letter_is_written(world, cv: Path) -> None:
    cv.write_bytes(b"")
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    assert "CV is empty: cv.pdf" in world.chat.last
    assert world.chat.actions() == [] and world.store.draft(job_id) is None
    assert world.writer.languages == [], "a letter that is of no use still costs money"


def test_a_cv_that_became_empty_after_the_preview_is_not_used(world, cv: Path) -> None:
    job_id = world.offer()
    world.press(f"apply:{job_id}")
    preview, content = len(world.chat.messages), cv.read_bytes()
    cv.write_bytes(b"")
    world.press(f"gmail:{job_id}", preview)
    assert world.drafts.made == [] and "CV is empty: cv.pdf" in world.chat.last
    cv.write_bytes(content)
    world.press(f"gmail:{job_id}", preview)
    assert [sent_files(message) for message in world.drafts.made] == [[content]]


@pytest.mark.parametrize("size", [0, 100, 5000])
@pytest.mark.parametrize("is_previewed", [True, False])
def test_a_damaged_version_is_not_used(world, cvs, profile, size: int, is_previewed: bool) -> None:
    job_id = world.offer()
    stored = world.store.job(job_id)
    built = cvs.build(plan_cv(profile, CvDetails(), stored.job), stored, datetime.now(UTC))
    if is_previewed:
        world.press(f"apply:{job_id}")
        assert "made for this listing" in world.chat.last
    built.path.write_bytes(built.path.read_bytes()[:size])
    world.press(f"{'gmail' if is_previewed else 'apply'}:{job_id}")
    assert world.drafts.made == []
    problem = "is not the file that was saved" if size else f"CV is empty: {built.path.name}"
    assert problem in world.chat.last
    assert len(world.writer.languages) == is_previewed
