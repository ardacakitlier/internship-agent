"""Google's servers as the tests need them. A test fails as soon as anything asks them to send, and
as soon as a draft arrives that names a recipient.
"""

import base64
import email
import email.policy
import json
import re
from collections.abc import Callable
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import parse_qs

import httpx

from internship_agent.google_account import SCOPE
from internship_agent.settings import AccountFiles
from internship_agent.web import drafting_client

CLIENT = {"client_id": "client.example", "client_secret": "not-a-real-secret"}
REFRESH, ACCESS, CODE = "refresh-for-tests", "access-for-tests", "code-for-tests"
Answer = httpx.Response | Exception | Callable[[httpx.Request], httpx.Response]


class FakeGoogle:
    """`instead` replaces the answer to 'token', 'profile', 'create', 'read' or 'revoke'."""

    def __init__(self) -> None:
        self.account, self.scope = "alex@example.com", SCOPE
        self.drafts: list[EmailMessage] = []
        self.asked: list[str] = []
        self.revoked: list[str] = []
        self.forms: list[dict[str, str]] = []
        self.instead: dict[str, Answer] = {}

    def connect(self) -> httpx.Client:
        """The program's own client, so its list of allowed requests holds in every test."""
        return drafting_client(httpx.MockTransport(self._answer))

    def _answer(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        assert "send" not in str(request.url).lower(), f"SENDING was asked for: {path}"
        name = {
            ("POST", "oauth2.googleapis.com", "/token"): "token",
            ("POST", "oauth2.googleapis.com", "/revoke"): "revoke",
            ("GET", "gmail.googleapis.com", "/gmail/v1/users/me/profile"): "profile",
            ("POST", "gmail.googleapis.com", "/gmail/v1/users/me/drafts"): "create",
        }.get((request.method, host, path))
        if name is None:
            assert request.method == "GET", f"{request.method} {path}"
            assert path.startswith("/gmail/v1/users/me/drafts/"), path
            name = "read"
        self.asked.append(name)
        if name in {"token", "revoke"}:
            fields = parse_qs(request.content.decode())
            self.forms.append({key: values[0] for key, values in fields.items()})
        else:
            assert request.headers["Authorization"] == f"Bearer {ACCESS}"
        instead = self.instead.get(name)
        if isinstance(instead, Exception):
            raise instead
        if instead is not None:
            return instead(request) if callable(instead) else instead
        return httpx.Response(200, json=getattr(self, f"_{name}")(request))

    def _token(self, _: httpx.Request) -> dict:
        answer = {"access_token": ACCESS, "expires_in": 3599, "scope": self.scope}
        if self.forms[-1]["grant_type"] == "authorization_code":
            answer["refresh_token"] = REFRESH
        return answer

    def _revoke(self, _: httpx.Request) -> dict:
        self.revoked.append(self.forms[-1]["token"])
        return {}

    def _profile(self, _: httpx.Request) -> dict:
        return {"emailAddress": self.account, "messagesTotal": 1}

    def _create(self, request: httpx.Request) -> dict:
        raw = base64.urlsafe_b64decode(json.loads(request.content)["message"]["raw"])
        # Looked up in the bytes, and not with a function of the program.
        assert not re.search(rb"^[\w-]*(to|cc)[ \t]*:", _headers(raw), re.I | re.M), "A RECIPIENT"
        self.drafts.append(email.message_from_bytes(raw, policy=email.policy.default))
        number = len(self.drafts)
        return {"id": f"r-{number}", "message": {"id": f"m{number}", "labelIds": ["DRAFT"]}}

    def _read(self, request: httpx.Request) -> dict:
        number = int(request.url.path.rpartition("r-")[2])
        return {"id": f"r-{number}", "message": {"raw": as_raw(self.drafts[number - 1])}}


def _headers(raw: bytes) -> bytes:
    return re.split(rb"\r?\n\r?\n", raw, maxsplit=1)[0]


def as_raw(message: EmailMessage) -> str:
    return base64.urlsafe_b64encode(message.as_bytes(policy=email.policy.SMTP)).decode()


def signed_in(folder: Path) -> AccountFiles:
    """The files of a student who has connected Gmail."""
    files = AccountFiles(folder / "gmail")
    files.folder.mkdir(parents=True, exist_ok=True)
    files.client.write_text(json.dumps({"installed": CLIENT}), encoding="utf-8")
    files.token.write_text(json.dumps({"refresh_token": REFRESH}), encoding="utf-8")
    return files
