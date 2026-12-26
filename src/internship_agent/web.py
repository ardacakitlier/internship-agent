"""How this program reads the web."""

import base64
import binascii
import re

import httpx

from . import __version__

USER_AGENT = f"internship-agent/{__version__} (personal internship search)"


def http_client() -> httpx.Client:
    return httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT})


class OnlyReading(Exception):
    """Something in a search tried to send data. That is a mistake in the program."""


def _refuse_to_send(request: httpx.Request) -> None:
    if request.method != "GET":
        raise OnlyReading(f"a search may only read, not {request.method} to {request.url.host}")


def reading_client() -> httpx.Client:
    """For searches. It can open pages, but not fill in a form, apply or send anything."""
    client = http_client()
    client.event_hooks = {"request": [_refuse_to_send]}
    return client


def _only_tell(request: httpx.Request) -> None:
    if request.url.host != "api.telegram.org" or not request.url.path.endswith("/sendMessage"):
        # Without the path, because the token stands in it.
        raise OnlyTelling(f"the daily run may only write to its owner, not to {request.url.host}")


class OnlyTelling(Exception):
    """The daily run tried more than a message. That is a mistake in the program."""


def telling_client() -> httpx.Client:
    """For the daily run. It can write a message on Telegram: no file, and it reads nothing."""
    client = http_client()
    client.follow_redirects = False
    client.event_hooks = {"request": [_only_tell]}
    return client


# Everything that Gmail is ever asked: to open and end the sign-in, whose account it is, to keep a
# draft, and to read that draft again. Google has no permission for drafts alone, so what the
# student allows would also let a program send. This list does not.
_DRAFTING = re.compile(
    r"POST https://oauth2\.googleapis\.com/(?:token|revoke)"
    r"|GET https://gmail\.googleapis\.com/gmail/v1/users/me/profile"
    r"|POST https://gmail\.googleapis\.com/gmail/v1/users/me/drafts"
    r"|GET https://gmail\.googleapis\.com/gmail/v1/users/me/drafts/[A-Za-z0-9_-]+\?format=raw"
)


# All that a draft may say about itself. A recipient is not in the list, in no way of writing it.
_ONE_EMAIL = re.compile(rb'\s*\{\s*"message"\s*:\s*\{\s*"raw"\s*:\s*"([\w-]+={0,2})"\s*\}\s*\}\s*')
_HEADERS_OF_A_DRAFT = re.compile(
    rb"(?:(?:From|Subject|Message-ID|MIME-Version|Content-Type):[^\r\n]*\r\n"
    rb"(?:[ \t][^\r\n]*\r\n)*)+\r\n",
    re.IGNORECASE,
)


class OnlyDrafts(Exception):
    """Something asked Google for more than a draft. That is a mistake in the program."""


def _names_no_recipient(content: bytes) -> bool:
    """Whether this is one whole email and nothing beside it, and no line of it says 'To'.

    It looks at the bytes that would leave, and trusts nothing that the program did before.
    """
    # Not with a JSON parser: of two fields with one name, Google could read the other one. And only
    # with '=' at the end, because Python stops reading there and another program may go on.
    if not (found := _ONE_EMAIL.fullmatch(content)):
        return False
    try:
        raw = base64.b64decode(found[1], altchars=b"-_")
    except binascii.Error:
        return False
    return _HEADERS_OF_A_DRAFT.match(raw) is not None


def _only_draft(request: httpx.Request) -> None:
    # Google can take another method than the real one from this header.
    is_disguised = "x-http-method-override" in request.headers
    if is_disguised or not _DRAFTING.fullmatch(f"{request.method} {request.url}"):
        # Without the rest of the address, because a draft or a key can stand in it.
        raise OnlyDrafts(f"only drafts, not {request.method} to {request.url.host}")
    is_new_draft = request.method == "POST" and request.url.path.endswith("/drafts")
    if is_new_draft and not _names_no_recipient(request.read()):
        raise OnlyDrafts("only drafts without a recipient")


def drafting_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """The only way to Google's servers. It can put a draft without a recipient into Gmail, and it
    cannot send one.

    `transport` is for tests, and the list above holds for them too.
    """
    return httpx.Client(
        timeout=30,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
        event_hooks={"request": [_only_draft]},
        transport=transport,
    )
