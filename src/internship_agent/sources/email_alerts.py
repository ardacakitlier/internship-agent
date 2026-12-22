"""Job alert emails that the student has set up on sites that do not allow bots.

The site sends the alert, and this only reads the student's own inbox. Links are shown to the
student and never opened. Messages are not marked as read, moved or deleted.
"""

import email
import email.policy
import imaplib
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from email.message import EmailMessage
from html.parser import HTMLParser

from ..filters import is_internship_title
from ..models import Job
from ..text import html_to_text, normalize
from . import JobFilter, SourceError

ALERT_SENDERS = ("linkedin.com", "pracuj.pl", "olx.pl", "indeed.com", "justjoin.it")
_HOST = "imap.gmail.com"
# IMAP wants English month names, whatever the computer's language is.
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LONGEST_TITLE = 120
_NAVIGATION = ("see ", "view ", "show ", "manage ", "zobacz ", "pokaz ", "wszystkie ", "all ")


class _Links(HTMLParser):
    """Collects (text, address) for every link."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href:
            self.found.append((" ".join("".join(self._text).split()), self._href))
            self._href = None


def _context(text: str, title: str) -> str:
    """The lines after the title, where alerts put the company and the place."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if title in line:
            return "\n".join(lines[index : index + 5])
    return title


def _without_login_token(url: str) -> str:
    """LinkedIn puts one-time sign-in tokens in its email links. The link works without them."""
    return url.split("?")[0] if "linkedin.com/" in url.split("?")[0] else url


def parse_alert(message: EmailMessage) -> list[Job]:
    body = message.get_body(preferencelist=("html",))
    if body is None:
        return []
    markup = body.get_content()
    sender = str(message.get("From", ""))
    site = next((s for s in ALERT_SENDERS if s in sender.lower()), "email")
    links = _Links()
    links.feed(markup)
    text = html_to_text(markup)
    jobs: dict[str, Job] = {}
    for title, url in links.found:
        is_title = (
            url.startswith("https://")
            and len(title) <= _LONGEST_TITLE
            and is_internship_title(title)
            and not normalize(title).startswith(_NAVIGATION)
        )
        if is_title:
            jobs.setdefault(
                title,
                Job(
                    source=f"{site} alert",
                    title=title,
                    url=_without_login_token(url),
                    # The alert itself is set up for Warsaw.
                    location="Warszawa",
                    description=_context(text, title),
                ),
            )
    return list(jobs.values())


class EmailAlerts:
    name = "email alerts"

    def __init__(
        self,
        address: str,
        app_password: str,
        senders: Iterable[str] = ALERT_SENDERS,
        days: int = 3,
    ) -> None:
        self._address = address
        self._password = app_password
        self._senders = tuple(senders)
        self._days = days

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        since_date = date.today() - timedelta(days=self._days)
        month = _MONTHS[since_date.month - 1]
        since = f"{since_date.day:02d}-{month}-{since_date.year}"
        jobs: list[Job] = []
        try:
            with imaplib.IMAP4_SSL(_HOST, timeout=30) as inbox:
                inbox.login(self._address, self._password)
                inbox.select("INBOX", readonly=True)
                for sender in self._senders:
                    _, found = inbox.search(None, "FROM", f'"{sender}"', "SINCE", since)
                    for number in (found[0] or b"").split():
                        _, parts = inbox.fetch(number.decode(), "(BODY.PEEK[])")
                        if parts and isinstance(parts[0], tuple):
                            message = email.message_from_bytes(
                                parts[0][1], policy=email.policy.default
                            )
                            jobs += [job for job in parse_alert(message) if wanted(job)]
        except (imaplib.IMAP4.error, OSError) as error:
            raise SourceError(f"Gmail: {error}") from error
        return jobs
