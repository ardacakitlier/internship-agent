"""SQLite storage: which jobs were seen, and how far each application got.

`jobs` holds one row per opening. `listings` holds every place it was seen, so one opening can
have an id from the company's own page and another from a search engine.
"""

import sqlite3
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .identity import FIRST_PARTY, contradict, listing_keys, title_key
from .models import Assessment, Decision, Job, Letter

JobStatus = Literal["new", "rejected", "offered", "skipped", "applied"]
DraftStatus = Literal["draft", "sending", "sent", "failed", "manual", "cancelled"]
Claim = Literal["claimed", "changed", "unclear", "closed"]

# Version 0 is the first release, which did not number its databases.
SCHEMA_VERSION = 1

_JOBS = """CREATE TABLE {name} (
    id INTEGER PRIMARY KEY,
    title_key TEXT NOT NULL,
    job TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    reason TEXT NOT NULL DEFAULT '',
    assessment TEXT,
    decision TEXT,
    seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""
_JOBS_INDEX = "CREATE INDEX jobs_by_title ON jobs(title_key)"
_LISTINGS = """CREATE TABLE listings (
    key TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    job_id INTEGER NOT NULL REFERENCES jobs(id)
)"""
_LISTINGS_INDEX = "CREATE INDEX listings_by_job ON listings(job_id)"
_DRAFTS = """CREATE TABLE drafts (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    recipient TEXT,
    letter TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    message_id INTEGER,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    content_hash TEXT
)"""
_META = "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"


class StoreError(Exception):
    """The database cannot be used by this version of the program."""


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
        try:
            self._prepare_schema(path)
        except BaseException:
            self._db.close()
            raise

    def _prepare_schema(self, path: Path | str) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION:
            raise StoreError(f"{path} was written by a newer version of internship-agent")
        has_data = self._db.execute("SELECT 1 FROM sqlite_master WHERE name = 'jobs'").fetchone()
        if has_data and str(path) != ":memory:":
            self._back_up(Path(f"{path}.v{version}.bak"))
        # One transaction: if anything fails, the old database is left as it was.
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            if has_data:
                self._migrate_from_0()
            else:
                for statement in (_JOBS.format(name="jobs"), _DRAFTS, _META):
                    self._db.execute(statement)
                for statement in (_JOBS_INDEX, _LISTINGS, _LISTINGS_INDEX):
                    self._db.execute(statement)
            self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def _back_up(self, path: Path) -> None:
        copy = sqlite3.connect(path)
        try:
            self._db.backup(copy)
        finally:
            copy.close()

    def _migrate_from_0(self) -> None:
        """Version 0 allowed one job per company and title, through a UNIQUE column.

        SQLite cannot drop that rule, so the table is copied. Job ids stay the same, because
        drafts and the buttons of old Telegram messages point at them.
        """
        self._db.execute(_JOBS.format(name="jobs_new"))
        self._db.execute(_LISTINGS)
        for row in self._db.execute("SELECT * FROM jobs ORDER BY id").fetchall():
            job = Job.model_validate_json(row["job"])
            self._db.execute(
                "INSERT INTO jobs_new VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (row["id"], title_key(job), *row[2:]),
            )
            # Two old rows can be one listing whose title was edited. The first one keeps the key.
            self._db.execute(
                "INSERT OR IGNORE INTO listings VALUES (?, ?, ?)",
                (listing_keys(job)[0], job.source, row["id"]),
            )
        # Left empty for old drafts, so they need a new preview before they can be sent.
        self._db.execute("ALTER TABLE drafts ADD COLUMN content_hash TEXT")
        self._db.execute("DROP TABLE jobs")
        self._db.execute("ALTER TABLE jobs_new RENAME TO jobs")
        self._db.execute(_JOBS_INDEX)
        self._db.execute(_LISTINGS_INDEX)

    def close(self) -> None:
        self._db.close()

    def add_job(self, job: Job) -> bool:
        """Store a job; False when the same opening was seen before, from any source."""
        return self.add_jobs([job]) == 1

    def add_jobs(self, jobs: Iterable[Job]) -> int:
        """Store the openings not seen before, and return how many there were.

        Takes a whole search at once, because only then is it visible that a source has several
        openings with the same company and title.
        """
        unique: dict[str, Job] = {}
        for job in jobs:
            unique.setdefault(listing_keys(job)[0], job)
        openings = Counter((job.source, title_key(job)) for job in unique.values())
        # The company's own pages first, so that copies from other sites attach to them.
        ordered = sorted(unique.values(), key=lambda job: job.source not in FIRST_PARTY)
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            return sum(
                self._add(job, is_only_one=openings[job.source, title_key(job)] == 1)
                for job in ordered
            )

    def _add(self, job: Job, is_only_one: bool) -> bool:
        if self._is_known_listing(job):
            return False
        job_id = self._same_opening_elsewhere(job, is_only_one)
        is_new = job_id is None
        if is_new:
            job_id = self._db.execute(
                "INSERT INTO jobs (title_key, job) VALUES (?, ?)",
                (title_key(job), job.model_dump_json()),
            ).lastrowid
        self._db.execute(
            "INSERT INTO listings VALUES (?, ?, ?)", (listing_keys(job)[0], job.source, job_id)
        )
        return is_new

    def _is_known_listing(self, job: Job) -> bool:
        best, *others = listing_keys(job)
        if self._db.execute("SELECT 1 FROM listings WHERE key = ?", (best,)).fetchone():
            return True
        # Stored by its link when no id was known, for example by the first release.
        return any(
            self._db.execute("UPDATE listings SET key = ? WHERE key = ?", (best, key)).rowcount
            for key in others
        )

    def _same_opening_elsewhere(self, job: Job, is_only_one: bool) -> int | None:
        if not title_key(job):
            return None
        rows = self._db.execute(
            "SELECT id, job FROM jobs WHERE title_key = ? ORDER BY id", (title_key(job),)
        ).fetchall()
        for row in rows:
            seen_on = {
                listing["source"]
                for listing in self._db.execute(
                    "SELECT source FROM listings WHERE job_id = ?", (row["id"],)
                )
            }
            # One site gives one opening one id, so a second id from it is a second opening.
            if job.source in seen_on:
                continue
            # With several to choose from, a copy from a search engine could be any of them.
            if not is_only_one and not seen_on & FIRST_PARTY:
                continue
            if not contradict(Job.model_validate_json(row["job"]), job):
                return int(row["id"])
        return None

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

    def save_draft(
        self, job_id: int, recipient: str | None, letter: Letter, content_hash: str | None
    ) -> bool:
        """Store a new letter; False when the job is closed or an email may already be out.

        Overwriting a draft that is 'sending' would forget that the email may have left, and
        the next press of Send would send a second one.
        """
        with self._db:
            cursor = self._db.execute(
                """INSERT INTO drafts (job_id, recipient, letter, content_hash)
                   SELECT id, ?, ?, ? FROM jobs WHERE id = ? AND status = 'offered'
                   ON CONFLICT(job_id) DO UPDATE SET recipient = excluded.recipient,
                       letter = excluded.letter, content_hash = excluded.content_hash,
                       status = 'draft', message_id = NULL, updated_at = CURRENT_TIMESTAMP
                   WHERE drafts.status NOT IN ('sending', 'sent')""",
                (recipient, letter.model_dump_json(), content_hash, job_id),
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

    def claim_draft(self, job_id: int, message_id: int, content_hash: str) -> Claim:
        """Move a draft to 'sending' exactly once. Only 'claimed' allows an email to leave.

        Every condition is in one UPDATE, so nothing can change between checking and claiming:
        - the job is still offered, not skipped or applied to
        - the draft is open, so a double tap cannot send two emails
        - the button belongs to the newest preview, because an older one must not send a text
          that the student has not seen above that button
        - the email, with its CV, is the one in that preview ('changed' when only this fails)
        """
        with self._db:
            cursor = self._db.execute(
                """UPDATE drafts SET status = 'sending', updated_at = CURRENT_TIMESTAMP
                   WHERE job_id = ? AND message_id = ? AND status IN ('draft', 'failed')
                     AND content_hash = ?
                     AND EXISTS (SELECT 1 FROM jobs
                                 WHERE jobs.id = drafts.job_id AND jobs.status = 'offered')""",
                (job_id, message_id, content_hash),
            )
            if cursor.rowcount == 1:
                return "claimed"
            job, draft = self.job(job_id), self.draft(job_id)
        if draft and draft.status == "sending":
            return "unclear"
        is_open = (
            job is not None
            and job.status == "offered"
            and draft is not None
            and draft.status in {"draft", "failed"}
            and draft.message_id == message_id
        )
        return "changed" if is_open else "closed"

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
