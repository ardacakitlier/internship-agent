"""Where a finished application waits for the student: as a draft in Gmail, or as a file in a trial.

Nothing here sends, and nothing here names a recipient. The student types that into Gmail and sends
the email there, alone and by hand.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from email import policy
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

from .message import recipients_in
from .models import DraftProblem

_MEANING: Mapping[DraftProblem, str] = {
    "login": "Gmail is not connected, or the sign-in has ended",
    "account": "the connected Gmail account is not the one that this email comes from",
    "refused": "Gmail refused the draft",
    "connection": "Gmail could not be reached",
    "file": "the draft could not be saved as a file",
    "addressed": "the email names a recipient, and only the student may add one",
}


class DraftError(Exception):
    """There is certainly no draft, so trying again is safe.

    It never repeats what the server said, because that can contain a part of the email.
    """

    def __init__(self, problem: DraftProblem) -> None:
        super().__init__(_MEANING[problem])
        self.problem: DraftProblem = problem


class OutcomeUnknown(Exception):
    """There may be a draft in Gmail. Only the student can find out, by looking into Drafts."""


@dataclass(frozen=True)
class GmailDraft:
    id: str
    message_id: str
    # Gmail showed the same subject, text and files again, and no recipient
    is_confirmed: bool


class DraftBox(Protocol):
    @property
    def is_test(self) -> bool:
        """Whether drafts are only files. What was approved for one way is not for the other."""
        ...

    def create(self, message: EmailMessage) -> GmailDraft | Path: ...


def as_bytes(message: EmailMessage) -> bytes:
    """As an email travels: with the line ends that every mail program expects.

    Everything that becomes a draft goes through here, and nothing with a recipient gets out.
    """
    if recipients_in(message):
        raise DraftError("addressed")
    return message.as_bytes(policy=policy.SMTP)


class FileDrafts:
    """Test mode: writes the exact email to a file that any mail program can open."""

    is_test = True

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def create(self, message: EmailMessage) -> Path:
        path = self._folder / f"{datetime.now():%Y-%m-%d_%H%M%S_%f}.eml"
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(as_bytes(message))
        except OSError as error:
            raise DraftError("file") from error
        return path
