"""The student's own Gmail inbox, opened read-only: nothing is marked, moved or deleted."""

import imaplib
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from typing import Any, Literal

_HOST, _TIMEOUT = "imap.gmail.com", 30
# IMAP wants English month names, whatever the computer's language is.
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_HEADERS = "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES)])"
_BATCH = 200
# Enough for the text of any email. What follows are attachments, which nobody here reads.
_MOST_BYTES = 500_000

InboxProblem = Literal["login", "connection", "answer"]
_MEANING: dict[InboxProblem, str] = {
    "login": "Gmail refused the sign-in",
    "connection": "Gmail could not be reached",
    "answer": "Gmail gave an unexpected answer",
}


class InboxError(Exception):
    """The inbox could not be read.

    It never repeats what the server said, because that can contain a part of an email.
    """

    def __init__(self, problem: InboxProblem) -> None:
        super().__init__(_MEANING[problem])
        self.problem = problem


class Inbox:
    def __init__(self, server: imaplib.IMAP4) -> None:
        self._server = server

    def find(self, since: date, sender: str = "") -> list[str]:
        """Numbers of messages. They are valid only while this inbox is open."""
        day = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
        criteria = ["FROM", f'"{sender}"'] if sender else []
        found = _accepted(self._server.search(None, *criteria, "SINCE", day))
        return [number.decode() for number in (found[0] or b"").split()]

    def headers(self, numbers: Sequence[str]) -> Iterator[tuple[str, bytes]]:
        """Who wrote, when and about what. Many at once, because the text is not needed yet."""
        for start in range(0, len(numbers), _BATCH):
            batch = ",".join(numbers[start : start + _BATCH])
            for part in _accepted(self._server.fetch(batch, _HEADERS)):
                if isinstance(part, tuple):  # (b"12 (BODY[...", the headers)
                    yield part[0].split()[0].decode(), part[1]

    def message(self, number: str) -> bytes | None:
        """The beginning of an email, or None when it was deleted in the meantime."""
        parts = _accepted(self._server.fetch(number, f"(BODY.PEEK[]<0.{_MOST_BYTES}>)"))
        # Gmail can put news about other messages in front of the answer.
        return next((part[1] for part in parts if isinstance(part, tuple)), None)


def _accepted(answer: tuple[str, list[Any]]) -> list[Any]:
    """A refused command must not look like an inbox without emails."""
    status, parts = answer
    if status != "OK":
        raise InboxError("answer")
    return parts


@contextmanager
def open_inbox(address: str, app_password: str) -> Iterator[Inbox]:
    try:
        with imaplib.IMAP4_SSL(_HOST, timeout=_TIMEOUT) as server:
            try:
                server.login(address, app_password)
            except imaplib.IMAP4.abort:
                raise
            except imaplib.IMAP4.error:
                raise InboxError("login") from None
            _accepted(server.select("INBOX", readonly=True))
            yield Inbox(server)
    except (imaplib.IMAP4.abort, OSError):
        raise InboxError("connection") from None
    except imaplib.IMAP4.error:
        raise InboxError("answer") from None
