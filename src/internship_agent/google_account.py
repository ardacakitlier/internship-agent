"""Connects the student's own Gmail account, without ever seeing a password.

The student signs in on Google's page in the browser (OAuth 2.0 for desktop programs, with PKCE).
Google sends the browser back to this computer with a code that only this program can exchange.
What is kept is one key for drafts, in `private/gmail`. It never goes to a log, to Telegram or into
a backup.
"""

import base64
import hashlib
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from .private_files import owner_only
from .settings import AccountFiles
from .web import drafting_client

# The narrowest permission that Google accepts for creating a draft. It cannot read the inbox.
SCOPE = "https://www.googleapis.com/auth/gmail.compose"
_ASK = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN = "https://oauth2.googleapis.com/token"
_REVOKE = "https://oauth2.googleapis.com/revoke"
_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
_PATIENCE = 300  # seconds for the student to sign in
_DONE = (
    "<!doctype html><meta charset=utf-8><title>InternOS</title>"
    "<p>Bu pencereyi kapatabilirsin, devamı terminalde."
    "<p>You can close this window. The terminal shows how it went."
)

AccountProblem = Literal[
    "no_client", "wrong_client", "denied", "timeout", "connection", "expired", "answer",
    "permission", "other_account", "api_off",
]  # fmt: skip
_MEANING: dict[AccountProblem, str] = {
    "no_client": "Google'dan inen istemci dosyası yok / there is no client file from Google yet",
    "wrong_client": "dosya 'Desktop app' türünde değil ya da artık geçersiz / "
    "the file is not of a client of the type 'Desktop app', or it is not valid any more",
    "denied": "izin verilmedi / the permission was not given",
    "timeout": "süre doldu, giriş yapılmadı / nobody signed in in time",
    "connection": "Google'a ulaşılamadı / Google could not be reached",
    "expired": "giriş yok, süresi doldu ya da geri alındı / no sign-in, or it has ended",
    "answer": "Google beklenmedik bir cevap verdi / Google gave an unexpected answer",
    "permission": "Google taslak izninden başka bir izin verdi / "
    "Google gave another permission than the one for drafts",
    "other_account": "bağlı hesap, profilindeki Gmail adresi değil / "
    "this is another account than the one in your profile",
    "api_off": "Google projende Gmail API açık değil / "
    "the Gmail API is not switched on in your Google project",
}

Connect = Callable[[], httpx.Client]


class AccountError(Exception):
    """It never repeats what Google said, because that can contain a key."""

    def __init__(self, problem: AccountProblem) -> None:
        super().__init__(_MEANING[problem])
        self.problem: AccountProblem = problem


@dataclass(frozen=True)
class _Client:
    id: str
    secret: str


def _read_client(files: AccountFiles) -> _Client:
    try:
        content = json.loads(files.client.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise AccountError("no_client") from None
    except (OSError, ValueError):
        raise AccountError("wrong_client") from None
    # The file also names addresses to sign in at. They are not used: only Google's own are.
    try:
        app = content["installed"]
        return _Client(str(app["client_id"]), str(app["client_secret"]))
    except (KeyError, TypeError):
        raise AccountError("wrong_client") from None


def _ask(client: httpx.Client, method: str, url: str, **request: Any) -> dict[str, Any]:
    try:
        answer = client.request(method, url, **request)
    except httpx.HTTPError:
        raise AccountError("connection") from None
    try:
        content = answer.json()
    except ValueError:
        content = None
    if not isinstance(content, dict):
        raise AccountError("connection" if answer.status_code >= 500 else "answer")
    if answer.status_code == 200:
        return content
    if answer.status_code >= 500 or answer.status_code == 429:
        raise AccountError("connection")
    if url == _TOKEN:
        raise AccountError("expired" if content.get("error") == "invalid_grant" else "wrong_client")
    if answer.status_code == 401:
        raise AccountError("expired")
    raise AccountError("api_off" if answer.status_code == 403 else "answer")


def access_token(client: httpx.Client, files: AccountFiles) -> str:
    """A key that works for an hour. It is never stored."""
    app = _read_client(files)
    try:
        saved = json.loads(files.token.read_text(encoding="utf-8"))["refresh_token"]
    except (OSError, ValueError, KeyError, TypeError):
        raise AccountError("expired") from None
    fields = {
        "client_id": app.id,
        "client_secret": app.secret,
        "refresh_token": str(saved),
        "grant_type": "refresh_token",
    }
    return _token_in(_ask(client, "POST", _TOKEN, data=fields))


def _token_in(answer: dict[str, Any]) -> str:
    # Google lets people untick a permission, and an older sign-in could hold a wider one.
    if answer.get("scope") != SCOPE:
        raise AccountError("permission")
    token = answer.get("access_token")
    if not isinstance(token, str) or not token:
        raise AccountError("answer")
    return token


def confirm_account(client: httpx.Client, token: str, account: str) -> None:
    """Asks Google whose key this is, and refuses every other account than `account`."""
    answer = _ask(client, "GET", _PROFILE, headers=bearer(token))
    found = str(answer.get("emailAddress", ""))
    if not found or found.casefold() != account.casefold():
        raise AccountError("other_account")


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def check_account(files: AccountFiles, account: str, connect: Connect = drafting_client) -> None:
    """Whether a draft could be created now, in this account. Creates none."""
    with connect() as client:
        confirm_account(client, access_token(client, files), account)


class _Answer(BaseHTTPRequestHandler):
    """Waits for the browser to come back from Google."""

    server: "_Waiting"
    timeout = 1  # Browsers open connections in advance, and one that is silent would hold up all.

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        given = {name: values[0] for name, values in parse_qs(parts.query).items()}
        # Any page in the browser can open this address. Only Google was told the state.
        is_ours = parts.path == "/" and secrets.compare_digest(
            given.get("state", "").encode(), self.server.state.encode()
        )
        if is_ours:
            self.server.given = given
        content = _DONE.encode() if is_ours else b""
        self.send_response(200 if is_ours else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        """Nothing: the address holds the code."""


class _Waiting(HTTPServer):
    timeout = 1

    def __init__(self, state: str) -> None:
        super().__init__(("127.0.0.1", 0), _Answer)  # only this computer, on a free port
        self.state = state
        self.given: dict[str, str] | None = None

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that hangs up early is no problem, and nothing about it is printed."""

    def wait(self, seconds: float) -> str:
        deadline = time.monotonic() + seconds
        while self.given is None:
            if time.monotonic() > deadline:
                raise AccountError("timeout")
            self.handle_request()
        if not (code := self.given.get("code")):
            raise AccountError("denied")
        return code


def sign_in(
    files: AccountFiles,
    account: str,
    open_page: Callable[[str], object],
    connect: Connect = drafting_client,
    seconds: float = _PATIENCE,
) -> None:
    """`open_page` shows Google's page to the student. `account` is the address it has to be."""
    app = _read_client(files)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    with _Waiting(state) as server:
        back = f"http://127.0.0.1:{server.server_port}"
        question = {
            "client_id": app.id,
            "redirect_uri": back,
            "response_type": "code",
            "scope": SCOPE,
            "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
            "code_challenge_method": "S256",
            "state": state,
            "prompt": "consent",  # so that the answer holds a key that lasts
        }
        open_page(f"{_ASK}?{urlencode(question)}")
        code = server.wait(seconds)
    fields = {
        "client_id": app.id,
        "client_secret": app.secret,
        "code": code,
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": back,
    }
    with connect() as client:
        answer = _ask(client, "POST", _TOKEN, data=fields)
        lasting = answer.get("refresh_token")
        try:
            token = _token_in(answer)
            if not isinstance(lasting, str) or not lasting:
                raise AccountError("answer")
            confirm_account(client, token, account)
        except AccountError:
            _revoke(client, lasting or answer.get("access_token"))
            raise
    _write(files.token, {"refresh_token": lasting})


def _write(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    owner_only(path.parent)
    path.touch(mode=0o600)
    owner_only(path)  # before the key is in it
    path.write_text(json.dumps(content), encoding="utf-8")


def _revoke(client: httpx.Client, token: object) -> bool:
    if not isinstance(token, str) or not token:
        return False
    try:
        return client.post(_REVOKE, data={"token": token}).status_code == 200
    except httpx.HTTPError:
        return False


def sign_out(files: AccountFiles, connect: Connect = drafting_client) -> bool:
    """Forgets the key in any case. False when Google did not confirm that it is worthless now."""
    try:
        saved = json.loads(files.token.read_text(encoding="utf-8")).get("refresh_token")
    except (OSError, ValueError, AttributeError):
        saved = None
    with connect() as client:
        is_revoked = _revoke(client, saved)
    files.token.unlink(missing_ok=True)
    return is_revoked
