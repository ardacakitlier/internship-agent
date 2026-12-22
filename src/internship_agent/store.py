"""SQLite storage: which jobs were seen, and how far each application got."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .models import Assessment, Decision, Job, Letter

JobStatus = Literal["new", "rejected", "offered", "skipped", "applied"]
DraftStatus = Literal["draft", "sending", "sent", "failed", "manual", "cancelled"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    job TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    reason TEXT NOT NULL DEFAULT '',
    assessment TEXT,
    decision TEXT,
    seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS drafts (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    recipient TEXT,
    letter TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    message_id INTEGER,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass(frozen=True)
class StoredJob:
    id: int
    job: Job
    status: JobStatus
    assessment: Assessment | None
    decision: Decision | None


@dataclass(frozen=True)
class Draft:
    job_id: int
    recipient: str | None
    letter: Letter
    status: DraftStatus
    message_id: int | None


class Store:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def add_job(self, job: Job) -> bool:
        """Store a job; False when it was seen before, from any source."""
        with self._db:
            cursor = self._db.execute(
                "INSERT OR IGNORE INTO jobs (fingerprint, job) VALUES (?, ?)",
                (job.fingerprint, job.model_dump_json()),
            )
        return cursor.rowcount == 1

    def job(self, job_id: int) -> StoredJob | None:
        row = self._db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _to_job(row) if row else None

    def jobs(self, status: JobStatus) -> list[StoredJob]:
        rows = self._db.execute("SELECT * FROM jobs WHERE status = ? ORDER BY id", (status,))
        return [_to_job(row) for row in rows]

    def set_status(self, job_id: int, status: JobStatus, reason: str = "") -> None:
        with self._db:
            self._db.execute(
                "UPDATE jobs SET status = ?, reason = ? WHERE id = ?", (status, reason, job_id)
            )

    def save_evaluation(self, job_id: int, assessment: Assessment, decision: Decision) -> None:
        with self._db:
            self._db.execute(
                "UPDATE jobs SET assessment = ?, decision = ? WHERE id = ?",
                (assessment.model_dump_json(), decision.model_dump_json(), job_id),
            )

    def count_by_status(self) -> dict[str, int]:
        rows = self._db.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")
        return {row["status"]: row["n"] for row in rows}

    def save_draft(self, job_id: int, recipient: str | None, letter: Letter) -> None:
        with self._db:
            self._db.execute(
                """INSERT INTO drafts (job_id, recipient, letter) VALUES (?, ?, ?)
                   ON CONFLICT(job_id) DO UPDATE SET recipient = excluded.recipient,
                       letter = excluded.letter, status = 'draft', message_id = NULL,
                       updated_at = CURRENT_TIMESTAMP""",
                (job_id, recipient, letter.model_dump_json()),
            )

    def link_draft_message(self, job_id: int, message_id: int) -> None:
        with self._db:
            self._db.execute(
                "UPDATE drafts SET message_id = ? WHERE job_id = ?", (message_id, job_id)
            )

    def draft(self, job_id: int) -> Draft | None:
        row = self._db.execute("SELECT * FROM drafts WHERE job_id = ?", (job_id,)).fetchone()
        return _to_draft(row) if row else None

    def draft_by_message(self, message_id: int) -> Draft | None:
        row = self._db.execute(
            "SELECT * FROM drafts WHERE message_id = ?", (message_id,)
        ).fetchone()
        return _to_draft(row) if row else None

    def claim_draft(self, job_id: int, message_id: int) -> bool:
        """Move a draft to 'sending' exactly once, so a double tap cannot send two emails.

        The message id has to match too: an older preview must not send a newer text that the
        student has not seen under that button.
        """
        with self._db:
            cursor = self._db.execute(
                """UPDATE drafts SET status = 'sending', updated_at = CURRENT_TIMESTAMP
                   WHERE job_id = ? AND message_id = ? AND status IN ('draft', 'failed')""",
                (job_id, message_id),
            )
        return cursor.rowcount == 1

    def set_draft_status(self, job_id: int, status: DraftStatus) -> None:
        with self._db:
            self._db.execute(
                "UPDATE drafts SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE job_id = ?",
                (status, job_id),
            )

    def get_meta(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = ?",
                (key, value, value),
            )


def _to_job(row: sqlite3.Row) -> StoredJob:
    return StoredJob(
        id=row["id"],
        job=Job.model_validate_json(row["job"]),
        status=row["status"],
        assessment=Assessment.model_validate_json(row["assessment"]) if row["assessment"] else None,
        decision=Decision.model_validate_json(row["decision"]) if row["decision"] else None,
    )


def _to_draft(row: sqlite3.Row) -> Draft:
    return Draft(
        job_id=row["job_id"],
        recipient=row["recipient"],
        letter=Letter.model_validate_json(row["letter"]),
        status=row["status"],
        message_id=row["message_id"],
    )
