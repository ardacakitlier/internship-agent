"""Shared by several tests: the wizard's answers, and a pretend Claude API."""

import json
import sqlite3
from datetime import UTC, datetime

import anthropic
import httpx2

# When a test asks the dashboard, a Wednesday.
NOW = datetime(2026, 12, 23, 11, 0, tzinfo=UTC)
ASSESSMENT_FIELDS = {
    "weekly_hours", "required_languages", "runs_during_term", "office_address", "skill_match",
    "reasons_for", "reasons_against",
}  # fmt: skip

# Turns a new database into one from before that version.
WITHOUT_VERSION_8 = "\n".join(
    [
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
