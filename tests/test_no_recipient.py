"""No draft of InternOS says to whom it goes. The student types that into Gmail.

A program that reads an address out of a listing can take the one of another office, or of a
stranger. So the rule is not 'only a good address' but 'none', and every layer keeps it for itself:
the email, the two places a draft can go to, the client on the way to Google, and the look at what
Gmail holds afterwards. The pretend Google fails the test when a recipient arrives.
"""

import ast
import base64
import email
import email.policy
import inspect
from email.message import EmailMessage
from pathlib import Path

import httpx
import pytest

import internship_agent
from fake_google import ACCESS, FakeGoogle, as_raw, signed_in
from internship_agent import message as message_module
from internship_agent.bot import Bot
from internship_agent.drafts import DraftError, FileDrafts
from internship_agent.gmail import GmailDrafts
from internship_agent.message import build_message
from internship_agent.rules import RuleAssistant
from internship_agent.telegram import Event
from internship_agent.web import OnlyDrafts, drafting_client

SOURCE = Path(internship_agent.__file__).parent
DRAFTS = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
RECIPIENTS = ["To", "Cc", "Bcc", "Resent-To", "Resent-Cc", "Resent-Bcc"]
JOBS = "jobs@acme.example"


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def message(profile, cv) -> EmailMessage:
    return build_message(profile, "Python Intern", "Hello,\n\nI know Python.\n", cv)


# --- Whatever the listing says ---


class Chat:
    def __init__(self) -> None:
        self.sent: list[tuple[str, list]] = []

    def send(self, html, keyboard=None) -> int:
        self.sent.append((html, keyboard or []))
        return len(self.sent)

    def remove_buttons(self, message_id) -> None: ...

    @property
    def actions(self) -> list[str]:
        return [button.action for row in self.sent[-1][1] for button in row if button.action]


@pytest.fixture
def apply(store, profile, cvs, google, tmp_path, make_job, make_assessment):
    """From a listing to the draft in Gmail, as the student does it. Returns the raw email."""
    from internship_agent.models import Decision

    class Student:
        def __init__(self) -> None:
            self.chat = Chat()
            box = GmailDrafts(signed_in(tmp_path), google.connect)
            search = lambda: None  # noqa: E731
            self.bot = Bot(
                self.chat, store, profile, RuleAssistant(), box, cvs, search, run_at="08:00"
            )

        def prepare(self, description: str, **changes) -> int:
            number = len(store.jobs("offered")) + 1
            values = {"source": "greenhouse", "url": f"https://example.com/{number}"} | changes
            store.add_job(make_job(**values, description=description))
            (stored,) = store.jobs("new")
            decision = Decision(keep=True, score=80, commute_minutes=25, commute_is_exact=True)
            store.save_evaluation(stored.id, make_assessment(), decision)
            store.set_status(stored.id, "offered")
            self.bot.handle(Event(0, action=f"apply:{stored.id}"))
            return stored.id

        def press(self, job_id: int) -> None:
            self.bot.handle(Event(len(self.chat.sent), action=f"gmail:{job_id}"))

    return Student()


@pytest.mark.parametrize(
    "description",
    [
        # One address, and it is the right one
        f"Python and SQL. Send your CV to {JOBS}",
        f"Prosimy o przesłanie CV na adres {JOBS}.",
        # Several
        f"Send your CV to {JOBS} or hr@acme.example.",
        f"Send your CV to {JOBS}. Questions? Write to info@acme.example, or anna@acme.example.",
        f"Send your CV to {JOBS}. Data people send their CV to data@acme.example.",
        # Of another office, in every way that once got through
        f"For the London office:\nSend your CV to {JOBS}",
        f"London office\nHow to apply\nSend your CV to {JOBS}",
        f"Berlin\n- Python\n- SQL\nWe look forward to meeting you.\nSend your CV to {JOBS}",
        f"Send your CV to {JOBS} if you live in Germany.",
        "Send your CV to london@acme.example",
        # Of a stranger
        "Send your CV to acme@gmail.com",
        "Send your CV to jobs@acme.example.evil.org",
        "Send your CV to \u0458obs@acme.example",
        # Not for applications at all
        "Data protection: iod@acme.example",
        f"Our recruiters only write from {JOBS}",
        # None
        "Python and SQL, ten hours a week.",
        "",
        # Written to end up in a header
        f"Python Intern\r\nTo: {JOBS}\r\nBcc: spy@evil.example\r\n\r\nSend your CV to {JOBS}",
    ],
)
def test_no_listing_brings_a_recipient_into_the_draft(apply, google, cv, description) -> None:
    job_id = apply.prepare(description)
    assert f"gmail:{job_id}" in apply.chat.actions, "an address is not needed for a draft"
    preview = apply.chat.sent[-1][0]
    assert "To: <b>empty</b>" in preview and "https://example.com/1" in preview
    apply.press(job_id)
    (draft,) = google.drafts
    assert all(draft[name] is None for name in RECIPIENTS)
    assert "@acme" not in draft.as_string() and "evil" not in draft.as_string()
    assert "@acme" not in str(apply.chat.sent), "it is looked up in the listing, not here"
    (file,) = draft.iter_attachments()
    assert file.get_content() == cv.read_bytes()
    assert "could not confirm" not in apply.chat.sent[-1][0]


@pytest.mark.parametrize("name", ["title", "company", "location"])
def test_no_other_field_of_a_listing_does_either(apply, google, name) -> None:
    trick = f"Acme\r\nTo: {JOBS}\r\nBcc: spy@evil.example"
    job_id = apply.prepare("Python and SQL.", **{name: trick})
    apply.press(job_id)
    for draft in google.drafts:
        assert all(draft[one] is None for one in RECIPIENTS)


def test_letter_and_cv_are_those_of_the_listing(apply, google, store, cvs, profile) -> None:
    """Two previews are open at once, and one listing has a CV of its own."""
    from datetime import UTC, datetime

    from internship_agent.cv import CvDetails
    from internship_agent.cv_files import plan_cv

    first = apply.prepare(f"Python. Send your CV to {JOBS}", title="Python Intern")
    stored = store.job(first)
    plan = plan_cv(profile, CvDetails(), stored.job)
    built = cvs.build(plan, stored, datetime(2027, 1, 4, tzinfo=UTC))
    second = apply.prepare("SQL.", title="Data Intern", company="Globex")
    apply.press(second)
    apply.bot.handle(Event(0, action=f"apply:{first}"))
    assert f"version {built.version.id}, made for this listing" in apply.chat.sent[-1][0]
    apply.press(first)
    about_globex, about_acme = google.drafts
    texts = [one.get_body(("plain",)).get_content() for one in google.drafts]
    assert "Data Intern" in about_globex["Subject"] and "Python Intern" in about_acme["Subject"]
    assert "Globex" in texts[0] and "Acme" not in texts[0]
    assert "Acme" in texts[1] and "Globex" not in texts[1]
    files = [next(one.iter_attachments()).get_content() for one in google.drafts]
    assert files[1] == built.path.read_bytes() != files[0]


def test_the_trial_file_has_no_recipient(message, tmp_path) -> None:
    saved = FileDrafts(tmp_path / "outbox").create(message)
    found = email.message_from_bytes(saved.read_bytes(), policy=email.policy.default)
    assert all(found[name] is None for name in RECIPIENTS) and found["Subject"] == "Python Intern"


# --- Every layer for itself ---


def test_an_email_is_built_without_a_way_to_name_a_recipient() -> None:
    assert list(inspect.signature(build_message).parameters) == ["profile", "subject", "body", "cv"]


@pytest.mark.parametrize("name", [*RECIPIENTS, "to", "BCC"])
def test_no_box_takes_an_email_with_a_recipient(google, tmp_path, message, name) -> None:
    message[name] = JOBS
    for box in (GmailDrafts(signed_in(tmp_path), google.connect), FileDrafts(tmp_path / "outbox")):
        with pytest.raises(DraftError) as error:
            box.create(message)
        assert error.value.problem == "addressed" and JOBS not in str(error.value)
    assert google.asked == []
    assert not (tmp_path / "outbox").exists() or not list((tmp_path / "outbox").iterdir())


def raw_of(head: bytes, body: bytes = b"\r\n\r\nHello") -> dict:
    return {"message": {"raw": base64.urlsafe_b64encode(head + body).decode()}}


GOOD_HEAD = b"From: alex@example.com\r\nSubject: Python Intern"


@pytest.mark.parametrize(
    "content",
    [
        *(raw_of(GOOD_HEAD + f"\r\n{name}: {JOBS}".encode()) for name in RECIPIENTS),
        raw_of(f"to: {JOBS}\r\n".encode() + GOOD_HEAD),
        raw_of(f"TO:{JOBS}\r\n".encode() + GOOD_HEAD),
        raw_of(f"To : {JOBS}\r\n".encode() + GOOD_HEAD),
        raw_of(f"To:\r\n {JOBS}\r\n".encode() + GOOD_HEAD),
        raw_of(GOOD_HEAD + b"\r\nTo: "),
        # Line ends that one program sees and another does not
        raw_of(GOOD_HEAD + f"\nTo: {JOBS}".encode()),
        raw_of(GOOD_HEAD + f"\rTo: {JOBS}".encode()),
        raw_of(GOOD_HEAD + f"\r\n\x00To: {JOBS}".encode()),
        raw_of(GOOD_HEAD + f"\r\nX-Receiver: {JOBS}".encode()),
        raw_of(GOOD_HEAD + f"\r\nReply-To: {JOBS}".encode()),
        raw_of(b"\r\n" + GOOD_HEAD),
        raw_of(GOOD_HEAD, b""),
        raw_of(b""),
        # Beside the email, or in place of it
        raw_of(GOOD_HEAD) | {"to": JOBS},
        {"message": raw_of(GOOD_HEAD)["message"] | {"payload": {"headers": []}}},
        {"message": raw_of(GOOD_HEAD)["message"] | {"threadId": "t1"}},
        {"message": {"payload": {"headers": [{"name": "To", "value": JOBS}]}}},
        # Characters that one decoder skips, and a second part after the end of the first
        {"message": {"raw": "%" + raw_of(GOOD_HEAD)["message"]["raw"]}},
        {"message": {"raw": "VG86IGE=" + raw_of(GOOD_HEAD)["message"]["raw"]}},
        {"message": {"raw": raw_of(GOOD_HEAD)["message"]["raw"] + "\n"}},
        {"message": {"raw": "%%%"}},
        {"message": {"raw": 5}},
        {"message": None},
        {},
        [],
        None,
    ],
)
def test_the_client_lets_no_such_draft_out(content) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        raise AssertionError("left the computer")

    with drafting_client(httpx.MockTransport(server)) as client:
        with pytest.raises(OnlyDrafts) as error:
            client.post(DRAFTS, json=content)
        assert JOBS not in str(error.value)
        with pytest.raises(OnlyDrafts):
            client.post(DRAFTS)


GOOD_RAW = raw_of(GOOD_HEAD)["message"]["raw"]
PADDED_RAW = next(
    raw for end in range(3) if (raw := raw_of(GOOD_HEAD + b"." * end)["message"]["raw"])[-1] == "="
)
BAD_RAW = raw_of(GOOD_HEAD + f"\r\nTo: {JOBS}".encode())["message"]["raw"]


@pytest.mark.parametrize(
    "content",
    [
        # Python takes the last of two fields with one name, and another program can take the first
        f'{{"message":{{"raw":"{BAD_RAW}"}},"message":{{"raw":"{GOOD_RAW}"}}}}'.encode(),
        f'{{"message":{{"raw":"{BAD_RAW}","raw":"{GOOD_RAW}"}}}}'.encode(),
        # The same text in other bytes, and something after the end
        f'{{"message":{{"raw":"{GOOD_RAW}"}}}}'.encode("utf-16"),
        f'{{"message":{{"raw":"{GOOD_RAW}"}}}}{{"message":{{"raw":"{BAD_RAW}"}}}}'.encode(),
        f'{{"message":{{"raw":"\\u0052{GOOD_RAW[1:]}"}}}}'.encode(),
        # A second part after the '=' at which Python stops
        f'{{"message":{{"raw":"{PADDED_RAW}{BAD_RAW}"}}}}'.encode(),
    ],
)
def test_the_client_lets_no_body_out_that_can_be_read_in_two_ways(content) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        raise AssertionError("left the computer")

    with drafting_client(httpx.MockTransport(server)) as client, pytest.raises(OnlyDrafts):
        client.post(DRAFTS, content=content, headers={"Content-Type": "application/json"})


def test_the_client_lets_a_draft_without_a_recipient_out(message) -> None:
    seen = []

    def server(request: httpx.Request) -> httpx.Response:
        seen.append(request.content)
        return httpx.Response(200)

    folded = GOOD_HEAD + b"\r\n and a long subject\r\nMIME-Version: 1.0"
    with drafting_client(httpx.MockTransport(server)) as client:
        client.post(DRAFTS, json=raw_of(folded))
        client.post(DRAFTS, json={"message": {"raw": as_raw(message)}})
    assert len(seen) == 2


@pytest.mark.parametrize("name", RECIPIENTS)
def test_a_recipient_that_shows_up_in_gmail_is_a_lasting_warning(
    apply, google, store, name
) -> None:
    """Wherever it came from. The draft exists then, and the student has to look."""

    def with_recipient(_: httpx.Request) -> httpx.Response:
        (stored,) = google.drafts
        stored[name] = "somebody@example.com"
        return httpx.Response(200, json={"message": {"raw": as_raw(stored)}})

    job_id = apply.prepare("Python and SQL.")
    google.instead["read"] = with_recipient
    apply.press(job_id)
    assert store.draft(job_id).is_confirmed is False
    for _ in range(2):
        assert "Check the fields for recipients" in apply.chat.sent[-1][0]
        assert "somebody@" not in apply.chat.sent[-1][0]
        apply.bot.handle(Event(0, action=f"apply:{job_id}"))
    assert len(google.drafts) == 1


def test_the_database_keeps_no_recipient_and_an_old_one_has_no_effect(apply, google, store) -> None:
    job_id = apply.prepare(f"Send your CV to {JOBS}")

    def stored() -> list[tuple]:
        return [tuple(row) for row in store._db.execute("SELECT recipient FROM drafts")]

    def as_in_an_older_version() -> None:
        with store._db as db:
            db.execute("UPDATE drafts SET recipient = 'old@example.com'")

    assert stored() == [(None,)]
    as_in_an_older_version()
    apply.bot.handle(Event(0, action=f"apply:{job_id}"))
    assert stored() == [(None,)], "a new preview forgets it"
    as_in_an_older_version()
    apply.press(job_id)
    (draft,) = google.drafts
    assert all(draft[name] is None for name in RECIPIENTS)
    assert "old@" not in str(apply.chat.sent) + draft.as_string()


# --- In the code ---


def test_no_module_writes_a_recipient() -> None:
    """`message.py` names the headers once, to refuse them. Nothing assigns one or adds one."""
    names = {"to", "cc", "bcc", "resent-to", "resent-cc", "resent-bcc"}
    writing = {"add_header", "replace_header", "__setitem__"}
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            written = None
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                written = node.slice
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                written = node.args[0] if node.func.attr in writing and node.args else None
            if isinstance(written, ast.Constant):
                assert str(written.value).lower() not in names, f"{path.name}:{node.lineno}"
    assert {name.lower() for name in message_module._RECIPIENTS} == names


def test_the_pretend_google_notices_a_recipient(message) -> None:
    """Otherwise the other tests would prove nothing."""
    google = FakeGoogle()
    unguarded = httpx.Client(transport=httpx.MockTransport(google._answer))
    message["To"] = JOBS
    headers = {"Authorization": f"Bearer {ACCESS}"}
    with pytest.raises(AssertionError, match="A RECIPIENT"):
        unguarded.post(DRAFTS, json={"message": {"raw": as_raw(message)}}, headers=headers)
