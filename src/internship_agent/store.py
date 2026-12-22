"""SQLite storage: which jobs were seen, and how far each application got."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .models import Assessment, Decision, Job, Letter

JobStatus = Literal["new", "rejected", "offered", "skipped", "applied"]
DraftStatus = Literal["draft", "sending", "sent", "failed", "manual", "cancelled"]
Claim = Literal["claimed", "unclear", "closed"]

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

    def save_draft(self, job_id: int, recipient: str | None, letter: Letter) -> bool:
        """Store a new letter; False when the job is closed or an email may already be out.

        Overwriting a draft that is 'sending' would forget that the email may have left, and
        the next press of Send would send a second one.
        """
        with self._db:
            cursor = self._db.execute(
                """INSERT INTO drafts (job_id, recipient, letter)
                   SELECT id, ?, ? FROM jobs WHERE id = ? AND status = 'offered'
                   ON CONFLICT(job_id) DO UPDATE SET recipient = excluded.recipient,
                       letter = excluded.letter, status = 'draft', message_id = NULL,
                       updated_at = CURRENT_TIMESTAMP
                   WHERE drafts.status NOT IN ('sending', 'sent')""",
                (recipient, letter.model_dump_json(), job_id),
            )
        return cursor.rowcount == 1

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

    def claim_draft(self, job_id: int, message_id: int) -> Claim:
        """Move a draft to 'sending' exactly once. Only 'claimed' allows an email to leave.

        Every condition is in one UPDATE, so nothing can change between checking and claiming:
        - the job is still offered, not skipped or applied to
        - the draft is open, so a double tap cannot send two emails
        - the button belongs to the newest preview, because an older one must not send a text
          that the student has not seen above that button
        """
        with self._db:
            cursor = self._db.execute(
                """UPDATE drafts SET status = 'sending', updated_at = CURRENT_TIMESTAMP
                   WHERE job_id = ? AND message_id = ? AND status IN ('draft', 'failed')
                     AND EXISTS (SELECT 1 FROM jobs
                                 WHERE jobs.id = drafts.job_id AND jobs.status = 'offered')""",
                (job_id, message_id),
            )
            if cursor.rowcount == 1:
                return "claimed"
            draft = self.draft(job_id)
        return "unclear" if draft and draft.status == "sending" else "closed"

    def skip_job(self, job_id: int) -> bool:
        """Close an offer together with its open draft, so no old preview can send it."""
        with self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET status = 'skipped' WHERE id = ? AND status = 'offered'", (job_id,)
            )
            if cursor.rowcount == 1:
                self._cancel_open_draft(job_id)
        return cursor.rowcount == 1

    def cancel_draft(self, job_id: int, message_id: int) -> bool:
        """Cancel the preview the button belongs to. A newer preview stays open."""
        with self._db:
            return self._cancel_open_draft(job_id, message_id)

    def _cancel_open_draft(self, job_id: int, message_id: int | None = None) -> bool:
        cursor = self._db.execute(
            """UPDATE drafts SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
               WHERE job_id = ? AND status IN ('draft', 'failed')
                 AND (? IS NULL OR message_id = ?)""",
            (job_id, message_id, message_id),
        )
        return cursor.rowcount == 1

    def mark_applied(self, job_id: int, draft_status: Literal["sent", "manual"]) -> None:
        """Close the draft and the job together, so a crash cannot leave the job open."""
        with self._db:
            self._db.execute(
                "UPDATE drafts SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE job_id = ?",
                (draft_status, job_id),
            )
            self._db.execute("UPDATE jobs SET status = 'applied' WHERE id = ?", (job_id,))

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
