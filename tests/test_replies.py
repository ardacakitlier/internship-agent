"""Recognizing answers to applications. Every email here is made up."""

import imaplib
import time
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage

import pytest

from internship_agent import replies as replies_module
from internship_agent.replies import classify, find_replies, is_news, read_header, text_of
from internship_agent.store import SentApplication

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
APPLIED = NOW - timedelta(days=10)


def application(job_id: int = 1, **changes: object) -> SentApplication:
    values = {
        "job_id": job_id,
        "company": "Acme Robotics Sp. z o.o.",
        "title": "Backend Intern",
        "recipient": "jobs@acme-robotics.example",
        "mail_id": f"<sent-{job_id}@example.com>",
        "applied_at": APPLIED,
        "open_since": APPLIED,
    }
    return SentApplication(**(values | changes))


def mail(
    sender: str = "Jan <jan@elsewhere.example>",
    subject: str = "News",
    text: str = "We would like to invite you to an interview.",
    sent_at: datetime | None = NOW - timedelta(days=1),
    answers: str = "",
    html: str = "",
) -> bytes:
    message = EmailMessage()
    message["From"], message["Subject"] = sender, subject
    message["Message-ID"] = f"<{abs(hash((sender, subject, text, answers)))}@elsewhere.example>"
    if sent_at:
        message["Date"] = sent_at
    if answers:
        message["In-Reply-To"] = answers
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    return bytes(message)


class Inbox:
    def __init__(self, *mails: bytes) -> None:
        self.mails = mails
        self.opened: list[int] = []

    def find(self, since: date) -> list[str]:
        return [str(number) for number in range(len(self.mails))]

    def headers(self, numbers: Sequence[str]) -> Iterator[tuple[str, bytes]]:
        for number in numbers:
            yield number, self.mails[int(number)].partition(b"\n\n")[0]

    def message(self, number: str) -> bytes:
        self.opened.append(int(number))
        return self.mails[int(number)]


def find(inbox: Inbox, *applications: SentApplication, known: Sequence[str] = ()):
    return find_replies(
        inbox, applications or [application()], date(2026, 12, 1), "Mira@example.com",
        lambda key: key in known, NOW,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Rejections
        ("Unfortunately, we have decided not to move forward with your application.", "rejection"),
        ("We won’t be moving\nforward with your candidacy at this time.", "rejection"),
        ("Thank you for the interview. We decided to proceed with other candidates.", "rejection"),
        ("After careful review we chose to go with another candidate for this role.", "rejection"),
        ("We are unable to offer you a position at this time.", "rejection"),
        ("We regret to inform you that the role has been filled.", "rejection"),
        ("The internship is no longer available.", "rejection"),
        ("Your application was unsuccessful on this occasion.", "rejection"),
        ("You have not been selected for the next stage.", "rejection"),
        ("Unfortunately we cannot invite you to an interview.", "rejection"),
        ("Dziękujemy za rozmowę. Niestety zdecydowaliśmy się na innego kandydata.", "rejection"),
        ("Z przykrością informujemy, że Twoja aplikacja została odrzucona.", "rejection"),
        ("Tym razem nie możemy zaproponować Ci stażu.", "rejection"),
        ("Pana kandydatura nie została zakwalifikowana do kolejnego etapu.", "rejection"),
        # Job offers
        ("Thank you for the interview! We are delighted to offer you the internship.", "job_offer"),
        ("We'd like to extend an offer for the Backend Intern role.", "job_offer"),
        ("Please find your offer letter attached.", "job_offer"),
        ("Z przyjemnością chcemy zaproponować Ci staż w naszym zespole.", "job_offer"),
        ("Chcielibyśmy przedstawić Ci ofertę pracy.", "job_offer"),
        # Interviews and tests
        ("We would like to invite you to a short video call next week.", "interview"),
        ("Could we schedule a 30-minute call on Tuesday?", "interview"),
        ("Please share your availability for next week.", "interview"),
        ("The next step is an online coding test. You have 5 days.", "interview"),
        ("We'd love to move you to the next stage of the process.", "interview"),
        ("Zapraszamy Cię na rozmowę kwalifikacyjną w czwartek.", "interview"),
        ("Chcielibyśmy umówić się na krótkie spotkanie online.", "interview"),
        ("W załączniku przesyłam zadanie rekrutacyjne.", "interview"),
        ("Proszę o podanie dogodnego terminu.", "interview"),
        # An interview is offered and moved, too
        ("We are pleased to offer you an interview.", "interview"),
        ("We would like to offer you a first video call on Monday.", "interview"),
        ("We are happy to extend an invitation to the next round.", "interview"),
        ("We regret to inform you that your interview has been rescheduled.", "interview"),
        ("Z przykrością informujemy, że rozmowa została przełożona na piątek.", "interview"),
        ("We are pleased to offer you the position of test engineer.", "job_offer"),
        ("We regret to inform you that you were not selected for an interview.", "rejection"),
        # Only a confirmation, whatever it says about later
        ("Thank you for applying to Acme.", "received"),
        ("We have received your application. If your profile matches, we will invite you to an "
         "interview.", "received"),
        ("Thanks for your interest! Our team will schedule interviews with selected candidates.",
         "received"),
        ("Thank you for your application. Unfortunately, we cannot reply to everyone.", "received"),
        ("Thank you for applying. If you do not hear from us within two weeks, your application "
         "was unsuccessful.", "received"),
        ("Dziękujemy za przesłanie aplikacji. Skontaktujemy się z wybranymi kandydatami, aby "
         "umówić rozmowę kwalifikacyjną.", "received"),
        ("Dziękujemy za aplikację. Jeśli Twój profil nas zainteresuje, zaprosimy Cię na rozmowę.",
         "received"),
        ("Dziękujemy za zainteresowanie naszą ofertą pracy.", "received"),
        # Nothing that a rule knows
        ("Could you send us your transcript of records?", "unclear"),
        ("Special offer! 20% off all shoes this week.", "unclear"),
        ("", "unclear"),
    ],
)  # fmt: skip
def test_what_an_email_seems_to_say(text: str, expected: str) -> None:
    assert classify("Your application", text) == expected


def test_the_subject_counts_only_when_the_company_wrote_it() -> None:
    assert classify("Interview invitation", "See the attachment.") == "interview"
    assert classify("Re: Interview invitation", "See the attachment.") == "unclear"
    assert classify("Odp: Interview invitation", "") == "unclear"


OWN_LETTER = "I am happy to schedule an interview. Please see my CV."


@pytest.mark.parametrize(
    "text",
    [
        f"Thank you, we have received your CV.\n\nOn Mon, Dec 14, 2026 Mira Halden\n"
        f"<mira@example.com> wrote:\n> Hello,\n> {OWN_LETTER}\n",
        f"On 14 Dec 2026, Mira wrote:\n> {OWN_LETTER}\n\nThank you, we have received your CV.",
        f"Thank you, we have received your CV.\n\n-----Original Message-----\n{OWN_LETTER}",
        f"Thank you, we have received your CV.\n\nFrom: Mira Halden\nSent: Monday\n\n{OWN_LETTER}",
        f"Otrzymaliśmy Twoje CV.\n\nW dniu 14.12.2026 o 10:00, Mira napisała:\n{OWN_LETTER}",
    ],
)
def test_the_quoted_application_is_not_the_answer(text: str) -> None:
    assert classify("Re: Application", text_of(mail(text=text))) == "received"


def test_an_email_that_is_only_a_web_page() -> None:
    message = EmailMessage()
    message.set_content(
        "<style>p{}</style><p>Dear Mira</p><p>We are pleased to offer you the internship</p>"
        "<div>On Monday Mira wrote:</div><blockquote>I regret to inform you</blockquote>",
        subtype="html",
    )
    assert classify("Hello", text_of(bytes(message))) == "job_offer"


@pytest.mark.parametrize(
    ("changes", "is_found"),
    [
        ({"answers": "<sent-1@example.com>", "text": "What is your phone number?"}, True),
        ({"sender": "jobs@acme-robotics.example", "text": "What is your phone number?"}, True),
        ({"sender": "Anna <anna@hr.acme-robotics.example>", "text": "Can you start in May?"}, True),
        # The company is known only by name, for example through a hiring system.
        ({"sender": "Acme Robotics <no-reply@greenhouse.io>"}, True),
        ({"sender": "no-reply@lever.co", "subject": "Your application to Acme Robotics"}, True),
        ({"sender": "Acme Robotics <no-reply@greenhouse.io>", "text": "Your code: 123"}, False),
        ({"sender": "shop@acme-robotics.example", "text": "Your order has been sent."}, False),
        ({"sender": "=?utf-8?Q?Kowalski=2C_Jan?= <jan@acme-robotics.example>", "text": "Hi"}, True),
        ({"sender": "hr@acmerobotics.example"}, True),
        # Somebody else
        ({}, False),
        ({"sender": "Acmeology <hr@acmeology.example>"}, False),
        ({"sender": "Acme Robotics <jobs-noreply@linkedin.com>"}, False),
        ({"sender": "mira@example.com", "answers": "<sent-1@example.com>"}, False),
        ({"sender": "hr@acmerobotics.example", "sent_at": APPLIED - timedelta(days=2)}, False),
    ],
)
def test_which_emails_are_answers(changes: dict, is_found: bool) -> None:
    replies = find(Inbox(mail(**changes)))
    assert [reply.job_ids for reply in replies] == ([(1,)] if is_found else [])


def test_the_text_of_other_emails_is_never_opened() -> None:
    inbox = Inbox(mail(subject="Private"), mail(answers="<sent-1@example.com>"), mail(sender="x@y"))
    assert len(find(inbox)) == 1
    assert inbox.opened == [1]


def test_a_shared_mail_provider_is_not_a_company() -> None:
    at_gmail = application(company="", recipient="acme.jobs@gmail.com")
    assert find(Inbox(mail(sender="friend@gmail.com")), at_gmail) == []
    assert len(find(Inbox(mail(sender="acme.jobs@gmail.com")), at_gmail)) == 1


def test_the_title_tells_two_applications_apart() -> None:
    both = application(1), application(2, title="Data Intern", recipient=None)
    sender = "Acme Robotics <no-reply@greenhouse.io>"
    named = mail(sender=sender, subject="Your application: Data Intern")
    unnamed = mail(sender=sender, subject="Your application")
    assert [reply.job_ids for reply in find(Inbox(named), *both)] == [(2,)]
    assert [reply.job_ids for reply in find(Inbox(unnamed), *both)] == [(1, 2)]
    answer = mail(sender=sender, answers="<sent-1@example.com>")
    assert [reply.job_ids for reply in find(Inbox(answer), *both)] == [(1,)]


def test_a_mail_server_is_not_the_company() -> None:
    bounce = mail(
        sender="Mail Delivery Subsystem <mailer-daemon@googlemail.com>",
        subject="Delivery Status Notification (Failure)",
        answers="<sent-1@example.com>",
        text="We regret to inform you that the address was not found.",
    )
    inbox = Inbox(bounce, mail(sender="postmaster@elsewhere.example"))
    assert [(reply.kind, reply.job_ids) for reply in find(inbox)] == [("undelivered", (1,))]
    assert inbox.opened == []


@pytest.mark.parametrize(
    ("kind", "stage", "expected"),
    [
        ("interview", None, True), ("unclear", None, True), ("received", None, True),
        ("interview", "interview", False), ("unclear", "interview", False),
        ("received", "interview", False), ("rejection", "interview", True),
        ("job_offer", "interview", True), ("undelivered", "interview", True),
    ],
)  # fmt: skip
def test_only_news_is_worth_a_question(kind, stage, expected: bool) -> None:
    assert is_news(kind, stage) is expected


@pytest.mark.parametrize("part", ["\n", " ", "x", "from:\n", "not ", "invite ", "> ", "On "])
def test_a_huge_email_is_read_quickly(part: str) -> None:
    text = text_of(mail(text="We received your CV.\n\n" + part * 300_000))
    started = time.perf_counter()
    assert classify("Hello", text) == "received"
    assert time.perf_counter() - started < 2


def test_an_unreadable_email_does_not_hide_the_next_one(monkeypatch, caplog) -> None:
    def fragile(content: bytes) -> str:
        if b"broken" in content:
            raise RuntimeError("SECRET")
        return text_of(content)

    monkeypatch.setattr(replies_module, "text_of", fragile)
    answers = "<sent-1@example.com>"
    assert len(find(Inbox(mail(answers=answers, text="broken"), mail(answers=answers)))) == 1
    assert "RuntimeError" in caplog.text and "SECRET" not in caplog.text


def test_a_lost_connection_is_not_blamed_on_an_email(monkeypatch) -> None:
    def lost(*_: object) -> bytes:
        raise imaplib.IMAP4.abort("connection lost")

    inbox = Inbox(mail(answers="<sent-1@example.com>"))
    monkeypatch.setattr(inbox, "message", lost)
    with pytest.raises(imaplib.IMAP4.abort):
        find(inbox)


def test_two_copies_of_one_email_are_one_answer() -> None:
    copy = mail(answers="<sent-1@example.com>")
    inbox = Inbox(copy, copy)
    assert len(find(inbox)) == 1
    assert inbox.opened == [0]


def test_an_answer_that_names_the_email_counts_whatever_the_clocks_say() -> None:
    late = application(applied_at=NOW)
    early = NOW - timedelta(days=4)
    assert find(Inbox(mail(answers="<sent-1@example.com>", sent_at=early)), late)
    assert not find(Inbox(mail(sender="jobs@acme-robotics.example", sent_at=early)), late)


def test_every_email_is_reported_once_and_in_order() -> None:
    late = mail(answers="<sent-1@example.com>", subject="B")
    early = mail(answers="<sent-1@example.com>", subject="A", sent_at=NOW - timedelta(days=3))
    replies = find(Inbox(late, early))
    assert [reply.received_at.day for reply in replies] == [17, 19]
    assert find(Inbox(late, early), known=[reply.key for reply in replies]) == []


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"From: =?no-such-charset?B?AAAA?= <a@b.example>\nDate: never",
        b"From: \xff\xfe\nSubject: =?utf-8?Q?=ZZ?=\nDate: Mon, 99 Foo 2026 99:99:99 +9999",
        b"Subject: =?ut\xff\xfef-8?Q?A?=",
        b"From: a@b.example\nDate: Mon, 21 Dec 2099 10:00:00 +0000",
    ],
)
def test_strange_headers_do_not_stop_the_program(raw: bytes) -> None:
    header = read_header(raw, NOW)
    assert header.sent_at == NOW, "neither missing nor in the future"
    assert len(header.key) == 64


@pytest.mark.parametrize(
    "line",
    ["jan@b.example", "<jan@b.example>", '"Kowalski, Jan" <jan@b.example>', "jan@b.example (Jan)",
     "Kowalski, Jan <Jan@B.example>", "=?utf-8?Q?Kowalski=2C_Jan?= <jan@b.example>",
     '"x@y.example" <jan@b.example>'],
)  # fmt: skip
def test_the_address_of_the_sender(line: str) -> None:
    assert read_header(f"From: {line}\nSubject: x".encode(), NOW).sender == "jan@b.example"


def test_strange_bodies_do_not_stop_the_program() -> None:
    assert classify("", text_of(b"Content-Type: text/plain; charset=no-such\n\nHello")) == "unclear"
    assert text_of(b"Content-Type: multipart/mixed; boundary=x\n\n--x\n") == "\n\n"
