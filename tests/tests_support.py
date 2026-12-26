"""Shared by several tests: the wizard's answers, a pretend Claude API and a pretend Telegram."""

import email
import email.policy
import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime

import anthropic
import httpx
import httpx2

# When a test asks the dashboard, a Wednesday.
NOW = datetime(2026, 12, 23, 11, 0, tzinfo=UTC)
ASSESSMENT_FIELDS = {
    "weekly_hours", "required_languages", "runs_during_term", "office_address", "skill_match",
    "reasons_for", "reasons_against",
}  # fmt: skip

# Turns a new database into one from before that version.
WITHOUT_VERSION_11 = "ALTER TABLE jobs DROP COLUMN text_gone_at;"
WITHOUT_VERSION_10 = f"""{WITHOUT_VERSION_11}
ALTER TABLE drafts DROP COLUMN is_confirmed;
ALTER TABLE cvs DROP COLUMN digest;"""
WITHOUT_VERSION_9 = f"""{WITHOUT_VERSION_10}
ALTER TABLE drafts DROP COLUMN gmail_draft;
ALTER TABLE drafts DROP COLUMN gmail_message;"""
WITHOUT_VERSION_8 = "\n".join(
    [
        WITHOUT_VERSION_9,
        "ALTER TABLE jobs DROP COLUMN closes_on;",
        "ALTER TABLE jobs DROP COLUMN closed_at;",
        *(
            f"ALTER TABLE searches DROP COLUMN {name};"
            for name in ("started_at", "origin", "listings", "suitable", "readings")
        ),
    ]
)
WITHOUT_VERSION_7 = f"""{WITHOUT_VERSION_8}
ALTER TABLE drafts DROP COLUMN cv_id;
DROP TABLE cvs;"""
WITHOUT_VERSION_6 = f"""{WITHOUT_VERSION_7}
DROP TABLE interviews;
DROP TABLE time_questions;
DROP TABLE calendar_events;
DROP TABLE calendars;"""
WITHOUT_VERSION_5 = f"""{WITHOUT_VERSION_6}
DROP TABLE replies;
ALTER TABLE jobs DROP COLUMN stage;
ALTER TABLE drafts DROP COLUMN mail_id;"""


def content(db: sqlite3.Connection) -> dict[str, list[dict]]:
    """Every row of every table, by column name."""
    tables = [name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    found = {}
    for table in tables:
        rows = db.execute(f"SELECT * FROM {table} ORDER BY rowid")
        names = [column[0] for column in rows.description]
        found[table] = [dict(zip(names, row, strict=True)) for row in rows]
    return found


def lost(before: dict[str, list[dict]], after: dict[str, list[dict]]) -> list[tuple]:
    """Rows and values that an update of the database dropped or changed."""
    return [
        (table, number, name)
        for table, rows in before.items()
        for number, row in enumerate(rows)
        for name, value in row.items()
        if (after[table][number : number + 1] or [{}])[0].get(name, "missing") != value
    ]


# Answers to every question of the setup wizard, with a few mistakes in between.
ANSWERS = [
    "tr", "Ada Örnek", "ada@example.com", "", "https://github.com/example", "",
    "Example University", "Computer Engineering", "üç", "3", "", "I like tools.",
    "Python, JavaScript, Git", "2", "çok iyi", "1", "", "backend", "Tile Quest", "A puzzle game",
    "", "",
    "B2", "Z9", "A2", "C2", "evim", "52.2297, 21.0122", "okul", "52.2560, 20.9890", "", "e",
    "08:00-14:00 ders", "sabah", "10:00-12:00 ders, 18:00-19:30 spor", "", "", "",
]  # fmt: skip

_Client = anthropic.Anthropic  # tests replace the original name

GOOD_ASSESSMENT = {
    "is_internship": True,
    "skill_match": 88,
    "listing_language": "en",
    "required_languages": [],
    "weekly_hours": None,
    "runs_during_term": None,
    "office_address": None,
    "reasons_for": ["Uses Python"],
    "reasons_against": [],
}


class FakeClaude:
    """Answers requests inside this process, so no test can reach the paid API."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.assessment: dict = dict(GOOD_ASSESSMENT)
        self.text: str | None = None  # instead of a proper answer
        self.stop_reason = "end_turn"
        self.status = 200
        self.offline = False
        self.usage: dict = {"input_tokens": 1000, "output_tokens": 200}

    def count(self, form: str) -> int:
        return sum(1 for request in self.requests if self._form(request) == form)

    @staticmethod
    def _form(request: dict) -> str:
        fields = request["output_config"]["format"]["schema"]["properties"]
        return "assessment" if "skill_match" in fields else "letter"

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.offline:
            raise httpx2.ConnectError("no network")
        if self.status != 200:
            error = {"type": "api_error", "message": "details"}
            return httpx2.Response(self.status, json={"type": "error", "error": error})
        letter = {"subject": "Internship", "body": f"Letter {len(self.requests)}"}
        answer = self.assessment if self._form(body) == "assessment" else letter
        text = self.text if self.text is not None else json.dumps(answer)
        message = {
            "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
            "content": [{"type": "text", "text": text}],
            "stop_reason": self.stop_reason, "stop_sequence": None, "usage": self.usage,
        }  # fmt: skip
        return httpx2.Response(200, json=message)

    def client(self, **options: object) -> anthropic.Anthropic:
        """With the library's normal retries, unless the program switches them off."""
        return _Client(
            api_key="test-key-123",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self)),
            **options,
        )


OWNER, STRANGER, GROUP = 4242, 6666, -100123
BOT_TOKEN = "123456789:" + "Not-a-real_token".ljust(35, "x")


class FakeTelegram:
    """Answers like the Bot API, inside this process. People write and press through it.

    When nothing is left to read, the next step of `script` runs. After the last one, the program
    is stopped as with Ctrl+C.
    """

    def __init__(self) -> None:
        self.sent: list[dict] = []  # the bodies of sendMessage
        self.files: list[tuple[int, str, bytes]] = []  # chat, name and content
        self.hosts: set[str] = set()
        self.script: list[Callable[[], object]] = []
        self.is_known = True
        self._updates: list[dict] = []
        self._number = 0
        self._messages = 0

    @property
    def last(self) -> str:
        return str(self.sent[-1]["text"])

    @property
    def last_id(self) -> int:
        return self._messages

    def buttons(self) -> list[str]:
        rows = self.keyboard()
        return [button["callback_data"] for row in rows for button in row if "url" not in button]

    def keyboard(self) -> list[list[dict[str, str]]]:
        rows: list[list[dict[str, str]]] = (
            self.sent[-1].get("reply_markup", {}).get("inline_keyboard", [])
        )
        return rows

    def write(self, text: str, sender: int = OWNER, chat: int | None = None, **more) -> None:
        self._add("message", self._message(5, sender, chat) | {"text": text, **more})

    def press(
        self, action: str, message: int = 0, sender: int = OWNER, chat: int | None = None
    ) -> None:
        shown = self._message(message or self.last_id, 0, chat or sender)
        query = {"id": "q", "from": {"id": sender}, "message": shown, "data": action}
        self._add("callback_query", query)

    def _message(self, number: int, sender: int, chat: int | None) -> dict:
        place = chat or sender
        kind = "private" if place > 0 else "supergroup"
        return {
            "message_id": number,
            "from": {"id": sender},
            "chat": {"id": place, "type": kind},
        }

    def _add(self, kind: str, content: dict) -> None:
        self._number += 1
        self._updates.append({"update_id": self._number, kind: content})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.hosts.add(request.url.host)
        if request.url.host != "api.telegram.org":
            return httpx.Response(503)
        if not self.is_known or f"/bot{BOT_TOKEN}/" not in str(request.url):
            return httpx.Response(401, json={"ok": False, "description": "Unauthorized"})
        method = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(200, json={"ok": True, "result": self._answer(method, request)})

    def _answer(self, method: str, request: httpx.Request) -> object:
        if method == "sendDocument":
            self.files.append(self._file(request))
            self._messages += 1
            return {"message_id": self._messages}
        body = json.loads(request.content)
        if method == "getMe":
            return {"id": 1, "is_bot": True, "username": "example_test_bot"}
        if method == "sendMessage":
            self._messages += 1
            self.sent.append(body | {"message_id": self._messages})
            return {"message_id": self._messages}
        if method != "getUpdates":
            return True
        self._updates = [one for one in self._updates if one["update_id"] >= body["offset"]]
        if not self._updates and body["timeout"]:
            if not self.script:
                raise KeyboardInterrupt
            self.script.pop(0)()
        return list(self._updates)

    @staticmethod
    def _file(request: httpx.Request) -> tuple[int, str, bytes]:
        head = f"Content-Type: {request.headers['content-type']}\r\n\r\n".encode()
        form = email.message_from_bytes(head + request.content, policy=email.policy.default)
        parts = {
            part.get_param("name", header="content-disposition"): part for part in form.iter_parts()
        }
        file = parts["document"]
        chat = int(parts["chat_id"].get_payload(decode=True))
        return chat, str(file.get_filename()), file.get_payload(decode=True)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))
