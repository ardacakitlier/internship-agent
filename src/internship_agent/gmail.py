"""Puts a finished application into the student's Gmail as a draft.

It has no way to send: `drafting_client` refuses every request that is not in its short list, and
every draft that names a recipient. Afterwards Gmail has to show that there is none.
"""

import base64
import binascii
import email
import json
import re
from collections.abc import Callable
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Any

import httpx

from .drafts import DraftError, GmailDraft, OutcomeUnknown, as_bytes
from .google_account import AccountError, Connect, access_token, bearer, confirm_account
from .message import body_of, recipients_in
from .models import DraftProblem
from .settings import AccountFiles
from .web import drafting_client

_DRAFTS = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
# Undocumented, and harmless when it stops working: then Gmail opens the list of drafts.
_PAGE = "https://mail.google.com/mail/#drafts"
_ID = re.compile(r"[A-Za-z0-9_-]+")
# Everything else that goes wrong with the account is solved by signing in again.
_PROBLEMS: dict[str, DraftProblem] = {"connection": "connection", "other_account": "account"}


def page_of(message_id: str | None) -> str:
    """Where the student opens the draft. It names no account, because it goes through Telegram."""
    return f"{_PAGE}?compose={message_id}" if message_id else _PAGE


class GmailDrafts:
    is_test = False

    def __init__(
        self,
        files: AccountFiles,
        connect: Connect = drafting_client,
        own_address: Callable[[], str] | None = None,
    ) -> None:
        """`own_address` reads the student's address again: the program can run for weeks, and an
        email with the address of an older profile must not become a draft.
        """
        self._files = files
        self._connect = connect
        self._own_address = own_address

    def create(self, message: EmailMessage) -> GmailDraft:
        """One request, never repeated. A second one could be a second draft.

        Just before it, with the same key, Google says whose account this is.
        """
        sender = parseaddr(str(message["From"]))[1]
        if self._own_address and self._own_address().casefold() != sender.casefold():
            raise DraftError("account")
        raw = base64.urlsafe_b64encode(as_bytes(message)).decode()  # refuses a recipient
        with self._connect() as client:
            try:
                token = access_token(client, self._files)
                confirm_account(client, token, sender)
            except AccountError as error:
                raise DraftError(_PROBLEMS.get(error.problem, "login")) from None
            headers = bearer(token)
            try:
                answer = client.post(_DRAFTS, headers=headers, json={"message": {"raw": raw}})
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
                raise DraftError("connection") from None
            except httpx.HTTPError as error:
                raise OutcomeUnknown(type(error).__name__) from None
            if 400 <= answer.status_code < 500:
                raise DraftError("login" if answer.status_code == 401 else "refused")
            draft_id, message_id = _ids_in(answer)
            is_confirmed = self._shows(client, headers, draft_id, message)
        return GmailDraft(draft_id, message_id, is_confirmed)

    def _shows(
        self, client: httpx.Client, headers: dict[str, str], draft_id: str, message: EmailMessage
    ) -> bool:
        """Reads the draft again. When that fails, the draft is there but nobody has checked it.

        The same holds when it has a recipient in Gmail, wherever that came from.
        """
        try:
            answer = client.get(f"{_DRAFTS}/{draft_id}?format=raw", headers=headers)
            raw = answer.raise_for_status().json()["message"]["raw"]
            found = email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=policy.default)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, binascii.Error):
            return False
        return not recipients_in(found) and _content(found) == _content(message)


def _ids_in(answer: httpx.Response) -> tuple[str, str]:
    """An answer without them does not say that there is no draft."""
    try:
        content: dict[str, Any] = answer.json()
        draft_id, message_id = content["id"], content["message"]["id"]
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError):
        raise OutcomeUnknown(f"status {answer.status_code}") from None
    if answer.status_code != 200 or not (
        _ID.fullmatch(str(draft_id)) and _ID.fullmatch(str(message_id))
    ):
        raise OutcomeUnknown(f"status {answer.status_code}")
    return str(draft_id), str(message_id)


def _content(message: EmailMessage) -> list[object]:
    """What has to be the same. Gmail may write the sender and the line ends in its own way."""
    files = [(file.get_filename(), file.get_content()) for file in message.iter_attachments()]
    words = body_of(message).split()
    return [str(message["Subject"]), words, files]
