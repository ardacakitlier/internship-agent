"""SQLite storage: which jobs were seen, and how far each application got.

`jobs` holds one row per opening. `listings` holds every place it was seen, so one opening can
have an id from the company's own page and another from a search engine. `ai_calls` counts every AI
request, and `ai_answers` keeps what the AI said about a listing, so it is not asked twice.
`events` and `searches` remember when something happened, mostly for the dashboard.
The search that runs now, or ran last, stands in `meta`.
`replies` remembers which emails were already recognized as answers, never what they say.
`interviews` are the times that the student entered, and `calendar_events` is a copy of the
calendars that they imported. `cvs` are the versions of the CV; the files are in `private/cv`.
"""

import secrets
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from .agenda import CalendarEvent, Interview
from .deadline import closing_day
from .identity import FIRST_PARTY, contradict, has_changed, listing_keys, title_key
from .models import (
    Assessment,
    Decision,
    EventDetail,
    Job,
    Letter,
    MailProblem,
    Reading,
    ReplyKind,
    SearchOrigin,
    SearchProgress,
    Stage,
)
from .settings import CallLimits
from .text import normalize

JobStatus = Literal["new", "rejected", "offered", "skipped", "applied"]
# 'draft' is a letter with its preview, and 'created' a draft in the student's Gmail. That is not an
# application: 'manual' is, and only the student says so. 'unclear' may be in Gmail or not.
# Versions that could still send emails left 'sent', and 'unconfirmed' for one that may have left.
DraftStatus = Literal[
    "draft", "creating", "unclear", "created", "failed", "manual", "cancelled",
    "unconfirmed", "sent",
]  # fmt: skip
Claim = Literal["claimed", "changed", "repeated", "unclear", "closed"]
# Before the approval of a draft that test mode has already saved.
_SAVED = "saved:"
# 'studio' was made by this program. 'own' is a copy of the student's file, taken for a draft.
CvKind = Literal["studio", "own"]
Operation = Literal["assessment", "letter", "revision"]
# 'started' stays when the program is closed in the middle of a request.
# 'unsent' failed before leaving this computer, and 'cached' did not need a request.
CallStatus = Literal["started", "ok", "failed", "unsent", "cached"]
# 'manual' is an application that the student made. 'creating', 'created' and 'unclear' are about
# the draft in Gmail, as in `DraftStatus`, and 'tested' is one that test mode saved as a file.
# 'sending', 'unconfirmed' and 'sent' come from versions that could still send emails.
# 'notified' is a line in the daily message, which asks for no answer, as 'offered' does.
# 'answered' is an email from the company, and what follows is what the student said about it.
# 'planned' is an interview that got a time, and 'unplanned' one that does not take place.
# 'edited' is a new text on the company's page after the listing was offered.
EventKind = Literal[
    "found", "offered", "skipped", "drafted", "cancelled", "sending", "tested", "failed",
    "unconfirmed", "sent", "manual", "answered", "interview", "job_offer", "rejection", "waiting",
    "planned", "unplanned", "notified", "creating", "created", "unclear", "edited",
]  # fmt: skip

# Version 0 is the first release, which did not number its databases.
# Version 1 tells openings apart by id. Version 2 adds the two AI tables.
# Version 3 records when things happen. Nothing is made up for what happened before it.
# Version 4 also records why an email did not leave.
# Version 5 follows an application after it was sent.
# Version 6 adds the calendar.
# Version 7 adds the versions of the CV, and which one went with an application.
# Version 8 records what a search read and found, and which listings have closed.
# Version 9 knows the draft in Gmail. No version after it sends emails.
# Version 10 knows whether Gmail showed the draft as it was approved, and which bytes a CV has.
# Version 11 knows whether the company's page has lost its text.
SCHEMA_VERSION = 11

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
# `recipient` stays empty: the student types it into Gmail. Older versions filled it in, and answers
# to those applications are recognized by it.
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
# Never the prompt, the listing, the CV or a key: only what is needed to count and to add up.
_AI_CALLS = """CREATE TABLE ai_calls (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    model TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL,
    requests INTEGER NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    cost_usd REAL
)"""
_AI_CALLS_INDEX = "CREATE INDEX ai_calls_by_time ON ai_calls(started_at)"
# The key is a hash of the whole request, so any change to it asks again.
_AI_ANSWERS = """CREATE TABLE ai_answers (
    key TEXT PRIMARY KEY,
    answer TEXT,
    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""
_EVENTS = """CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    kind TEXT NOT NULL,
    detail TEXT
)"""
_EVENTS_INDEX = "CREATE INDEX IF NOT EXISTS events_by_job ON events(job_id, kind)"
_SEARCHES = """CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY,
    finished_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    found INTEGER NOT NULL,
    offered INTEGER NOT NULL,
    failed_sources INTEGER NOT NULL
)"""
# 'open' waits for the student, who has read the email and says what it means. `message_id` is the
# message that asked for it.
_REPLIES = """CREATE TABLE replies (
    key TEXT PRIMARY KEY,
    job_id INTEGER REFERENCES jobs(id),
    kind TEXT NOT NULL,
    received_at TEXT NOT NULL,
    status TEXT NOT NULL,
    message_id INTEGER
)"""
_REPLIES_INDEX = "CREATE INDEX replies_by_job ON replies(job_id, status)"
# Times are UTC, as everywhere here. `reminded` is the shortest notice that was given, in hours.
# An id is never used again, because other calendars recognize the interview by it.
_INTERVIEWS = """CREATE TABLE interviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    place TEXT NOT NULL,
    reminded INTEGER
)"""
# The messages that asked for the time of an interview, or showed the one with `interview_id`. An
# answer to one of them gives the time.
_TIME_QUESTIONS = """CREATE TABLE time_questions (
    message_id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    interview_id INTEGER
)"""
_CALENDARS = """CREATE TABLE calendars (
    name TEXT PRIMARY KEY,
    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""
_CALENDAR_EVENTS = """CREATE TABLE calendar_events (
    calendar TEXT NOT NULL REFERENCES calendars(name),
    title TEXT NOT NULL,
    place TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    is_all_day INTEGER NOT NULL,
    is_busy INTEGER NOT NULL
)"""
# `key` tells whether the content is still the same. An id is never used again, because the student
# names a version by it.
_CVS = """CREATE TABLE cvs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    kind TEXT NOT NULL,
    job_id INTEGER REFERENCES jobs(id),
    key TEXT NOT NULL,
    file TEXT NOT NULL,
    pages INTEGER
)"""
# What happened last to the interviews of a job. After 'planned' the time is known.
_LAST_PLAN = """SELECT kind FROM events
    WHERE job_id = jobs.id AND kind IN ('interview', 'planned', 'unplanned')
    ORDER BY id DESC LIMIT 1"""
# In `jobs`: `closes_on` is the last day to apply, when the listing says so. `closed_at` is when the
# company's own page did not show it any more.
# In `searches`: `found` are the new openings, as before, and `listings` everything that was shown.
# Of searches before this version, the new columns stay empty.
_VERSION_8 = (
    "ALTER TABLE jobs ADD COLUMN closes_on TEXT",
    "ALTER TABLE jobs ADD COLUMN closed_at TEXT",
    "ALTER TABLE searches ADD COLUMN started_at TEXT",
    "ALTER TABLE searches ADD COLUMN origin TEXT",
    "ALTER TABLE searches ADD COLUMN listings INTEGER",
    "ALTER TABLE searches ADD COLUMN suitable INTEGER",
    "ALTER TABLE searches ADD COLUMN readings TEXT",
)
# In `drafts`: `gmail_draft` is Gmail's name for the draft, and `gmail_message` for the email in it.
# An email that was interrupted by the last version that could send may have left.
_VERSION_9 = (
    "ALTER TABLE drafts ADD COLUMN gmail_draft TEXT",
    "ALTER TABLE drafts ADD COLUMN gmail_message TEXT",
    "UPDATE drafts SET status = 'unconfirmed' WHERE status = 'sending'",
)
# In `jobs`: since when the company's page shows the opening without any text. `job` still has the
# old one, and what was found out from it stays, but its address for applications does not count.
# In `drafts`: `is_confirmed` is 1 when Gmail showed the same content again. Empty means that nobody
# knows, also for older drafts. In `cvs`: `digest` is the SHA-256 of the file as it was saved.
_VERSION_11 = ("ALTER TABLE jobs ADD COLUMN text_gone_at TEXT",)
_VERSION_10 = (
    "ALTER TABLE drafts ADD COLUMN is_confirmed INTEGER",
    "ALTER TABLE cvs ADD COLUMN digest TEXT",
)
_VERSION_7 = (_CVS, "ALTER TABLE drafts ADD COLUMN cv_id INTEGER REFERENCES cvs(id)")
_VERSION_6 = (
    _INTERVIEWS,
    _TIME_QUESTIONS,
    _CALENDARS,
    _CALENDAR_EVENTS,
    "CREATE INDEX calendar_events_by_time ON calendar_events(ends_at)",
)
_VERSION_5 = (
    "ALTER TABLE jobs ADD COLUMN stage TEXT",
    "ALTER TABLE drafts ADD COLUMN mail_id TEXT",
    _REPLIES,
    _REPLIES_INDEX,
)
# In `meta`: when the inbox was last read, and since when that fails.
REPLIES_READ_AT = "replies_read_at"
REPLIES_FAILED_AT = "replies_failed_at"
# In `meta`: since when the calendar link does not work.
CALENDAR_FAILED_AT = "calendar_failed_at"
# The calendar behind that link. The other calendars are files, and have the names of these.
LINKED_CALENDAR = "link"
# In `meta`: the version of the CV that goes with every application, instead of the student's file.
CV_IN_USE = "cv_in_use"
# In `meta`: the last day in Poland whose daily run is done, and how far the newest one is.
LAST_RUN = "last_run"
DAILY_RUN = "daily_run"
# In `meta`: the `SearchProgress` of the search that runs now, or ran last.
_SEARCH_PROGRESS = "search_progress"
# In `meta`, only when the database is older than its events: since when they are recorded.
HISTORY_SINCE = "history_since"
# In `meta`, only after a backup was restored: new listings get higher numbers than this.
_NUMBERS_AFTER = "numbers_after"
# After a restore, numbers go on from a place in this range that is left to chance. Nothing in the
# backup or on this computer knows which ones were given after it was made, or after it was restored
# before. With a thousand listings each time, two restores meet about twice in a billion.
_RANGE_OF_NUMBERS = 10**12

# Failed and interrupted requests count too: it is unknown whether they were billed.
_COUNTED = "status IN ('started', 'ok', 'failed')"
# Whether one can still apply. The search and the dashboard both ask with this rule, so they agree
# on what is open. An opening that no source has shown for 30 days is probably closed too.
LISTING_STATE = """CASE
    WHEN jobs.closed_at IS NOT NULL THEN 'closed'
    WHEN jobs.closes_on < date('now') THEN 'expired'
    WHEN jobs.seen_at < datetime('now', '-30 days') THEN 'unseen'
    ELSE 'listed' END"""
STILL_LISTED = f"({LISTING_STATE}) = 'listed'"
# A draft of which nobody knows whether Gmail has it. Creating one takes seconds, so after minutes
# the program was closed in the middle of it, and did not start again to find out.
UNCLEAR = """(drafts.status = 'unclear' OR
    (drafts.status = 'creating' AND drafts.updated_at < datetime('now', '-5 minutes')))"""

# In the student's Gmail, as a draft or as an email, or it may be. Its CV has to stay as it was.
IN_GMAIL = """(drafts.gmail_draft IS NOT NULL
    OR drafts.status IN ('creating', 'unclear', 'unconfirmed', 'sent'))"""

# When an application was made: when the student said so. An email of an older version counts from
# the moment it left, even if that was confirmed days later.
APPLIED_AT = """COALESCE(
    CASE drafts.status WHEN 'sent' THEN
        (SELECT MAX(at) FROM events WHERE job_id = jobs.id AND kind = 'sending') END,
    drafts.updated_at)"""

READINGS = TypeAdapter(list[Reading])

# What a new state of a draft adds to the history.
_EVENT_OF: dict[DraftStatus, EventKind] = {
    "creating": "creating",
    "failed": "failed",
    "unclear": "unclear",
}


ListingState = Literal["listed", "closed", "expired", "unseen"]


class StoreError(Exception):
    """The database cannot be used by this version of the program."""


@dataclass(frozen=True)
class StoredJob:
    id: int
    job: Job
    status: JobStatus
    assessment: Assessment | None
    decision: Decision | None
    stage: Stage | None = None  # only for 'applied'
    is_text_gone: bool = False  # `job` has the last text that the company's page showed


@dataclass(frozen=True)
class Added:
    """What became of the listings of one search."""

    listings: int
    new: int  # openings that were not known, from any source
    job_ids: frozenset[int]


@dataclass(frozen=True)
class SentApplication:
    """What an answer can be recognized by."""

    job_id: int
    company: str
    title: str
    recipient: str | None  # only from versions that still filled it in
    mail_id: str | None
    applied_at: datetime
    open_since: datetime  # since when an answer is looked for


@dataclass(frozen=True)
class Draft:
    job_id: int
    letter: Letter
    status: DraftStatus
    message_id: int | None
    # What a press of "Create Gmail draft" agrees to, see `claim_draft`. None: to nothing
    approval: str | None
    gmail_message: str | None = None  # the email in Gmail's draft
    is_confirmed: bool = False  # Gmail showed it again, and it was what the student had approved

    def shows(self, approval: str) -> bool:
        """Whether its preview showed exactly this, also when test mode has saved it since."""
        return self.approval is not None and self.approval.removeprefix(_SAVED) == approval

    @property
    def is_unclear(self) -> bool:
        """The bot does one thing at a time, so a draft it finds in 'creating' was interrupted."""
        return self.status in {"creating", "unclear", "unconfirmed"}


@dataclass(frozen=True)
class CvVersion:
    id: int
    saved_at: str
    kind: CvKind
    job_id: int | None  # the listing that it was made for
    key: str
    file: str  # a name in `private/cv`
    pages: int | None
    digest: str | None = None  # of the saved file. Versions before 10 have none


@dataclass(frozen=True)
class CvUse:
    """An application that a version of the CV is in, or may be in."""

    cv_id: int
    job_id: int


@dataclass(frozen=True)
class SavedCalendar:
    name: str
    saved_at: str
    events: int


@dataclass(frozen=True)
class Tokens:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0


@dataclass(frozen=True)
class SavedAnswer:
    """What the AI answered to one request; None when that could not be used."""

    json: str | None


@dataclass(frozen=True)
class AiUsage:
    """Totals since one moment, or between two."""

    assessments: int
    letters: int
    failed: int
    cache_hits: int
    requests: int
    tokens: Tokens
    cost_usd: float
    without_cost: int  # calls that no price was known for


class Store:
    def __init__(self, path: Path | str) -> None:
        self._db = self._connect(path)
        self._db.row_factory = sqlite3.Row
        try:
            self._prepare_schema(path)
        except BaseException:
            self._db.close()
            raise

    def _connect(self, path: Path | str) -> sqlite3.Connection:
        return sqlite3.connect(path)

    def _prepare_schema(self, path: Path | str) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION:
            raise StoreError(f"{path} was written by a newer version of internship-agent")
        # One transaction: if anything fails, the old database is left as it was.
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if version == SCHEMA_VERSION:
                return  # Another command updated it while this one waited.
            has_data = self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'jobs'"
            ).fetchone()
            if has_data and str(path) != ":memory:":
                _back_up(path, Path(f"{path}.v{version}.bak"))
            if not has_data:
                for statement in (_JOBS.format(name="jobs"), _DRAFTS, _META):
                    self._db.execute(statement)
                for statement in (_JOBS_INDEX, _LISTINGS, _LISTINGS_INDEX):
                    self._db.execute(statement)
            elif version == 0:
                self._migrate_from_0()
            if version < 2:
                for statement in (_AI_CALLS, _AI_CALLS_INDEX, _AI_ANSWERS):
                    self._db.execute(statement)
            for statement in (_EVENTS, _EVENTS_INDEX, _SEARCHES):
                self._db.execute(statement)
            if version == 3:
                self._db.execute("ALTER TABLE events ADD COLUMN detail TEXT")
            if version < 5:
                for statement in _VERSION_5:
                    self._db.execute(statement)
            if version < 6:
                for statement in _VERSION_6:
                    self._db.execute(statement)
            if version < 7:
                for statement in _VERSION_7:
                    self._db.execute(statement)
            if version < 8:
                for statement in _VERSION_8:
                    self._db.execute(statement)
                for row in self._db.execute("SELECT id, job FROM jobs").fetchall():
                    self._save_closing_day(row["id"], Job.model_validate_json(row["job"]))
            if version < 9:
                for statement in _VERSION_9:
                    self._db.execute(statement)
            if version < 10:
                for statement in _VERSION_10:
                    self._db.execute(statement)
            for statement in _VERSION_11:
                self._db.execute(statement)
            if has_data and version < 3:
                self._db.execute(
                    "INSERT OR IGNORE INTO meta VALUES (?, CURRENT_TIMESTAMP)", (HISTORY_SINCE,)
                )
            self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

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
        # Left empty for old drafts, so they need a new preview before anything is done with them.
        self._db.execute("ALTER TABLE drafts ADD COLUMN content_hash TEXT")
        self._db.execute("DROP TABLE jobs")
        self._db.execute("ALTER TABLE jobs_new RENAME TO jobs")
        self._db.execute(_JOBS_INDEX)
        self._db.execute(_LISTINGS_INDEX)

    def close(self) -> None:
        self._db.close()

    def continue_from_backup(self) -> None:
        """Buttons in Telegram and entries in other calendars can be newer than the backup.

        They name listings, interviews and versions of the CV by number, so those that come now get
        numbers that were not used before. An open letter may have been sent after the backup.
        Without its hash, the bot shows it again before it can be sent.
        """
        with self._db:
            (highest,) = self._db.execute(
                """SELECT MAX(
                       (SELECT COALESCE(MAX(id), 0) FROM jobs),
                       (SELECT COALESCE(MAX(CAST(value AS INTEGER)), 0) FROM meta WHERE key = ?),
                       (SELECT COALESCE(MAX(seq), 0) FROM sqlite_sequence
                        WHERE name IN ('interviews', 'cvs'))
                   )""",
                (_NUMBERS_AFTER,),
            ).fetchone()
            number = highest + 1 + secrets.randbelow(_RANGE_OF_NUMBERS)
            self._db.execute(
                "INSERT OR REPLACE INTO meta VALUES (?, ?)", (_NUMBERS_AFTER, str(number))
            )
            for table in ("interviews", "cvs"):
                self._db.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
                self._db.execute("INSERT INTO sqlite_sequence VALUES (?, ?)", (table, number))
            self._db.execute(
                "UPDATE drafts SET content_hash = NULL WHERE status IN ('draft', 'failed')"
            )

    def add_job(self, job: Job) -> bool:
        """Store a job; False when the same opening was seen before, from any source."""
        return self.add_jobs([job]) == 1

    def add_jobs(self, jobs: Iterable[Job]) -> int:
        """Store the openings not seen before, and return how many there were."""
        return self.add_search_results(jobs).new

    def add_search_results(
        self,
        jobs: Iterable[Job],
        complete: Iterable[tuple[str, str]] = (),
        is_wanted: Callable[[Job], bool] = lambda _: True,
    ) -> Added:
        """Store the openings not seen before, and note which others are gone.

        Takes a whole search at once, because only then is it visible that a source has several
        openings with the same company and title. `complete` are the sources and companies whose
        own page was read to the end: what it does not show any more is closed. `is_wanted` is the
        filter of this search. What it leaves out says nothing about the page.
        """
        unique: dict[str, Job] = {}
        for job in jobs:
            unique.setdefault(listing_keys(job)[0], job)
        openings = Counter((job.source, title_key(job)) for job in unique.values())
        # The company's own pages first, so that copies from other sites attach to them.
        ordered = sorted(unique.values(), key=lambda job: job.source not in FIRST_PARTY)
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            added = [
                self._add(job, is_only_one=openings[job.source, title_key(job)] == 1)
                for job in ordered
            ]
            # Which of the company's own pages show an opening. A copy elsewhere proves nothing.
            pages: defaultdict[int, dict[str, Job]] = defaultdict(dict)
            for job, (job_id, _) in zip(ordered, added, strict=True):
                if job.source in FIRST_PARTY:
                    pages[job_id][job.source] = job
            for source, company in complete:
                self._close_missing(source, company, pages, is_wanted)
        job_ids = frozenset(job_id for job_id, _ in added)
        return Added(len(unique), sum(is_new for _, is_new in added), job_ids)

    def _close_missing(
        self,
        source: str,
        company: str,
        pages: Mapping[int, Mapping[str, Job]],
        is_wanted: Callable[[Job], bool],
    ) -> None:
        """Only what this page itself had shown. When it comes back, it is open again."""
        if source not in FIRST_PARTY:
            return
        # By the key, because the stored text can come from a site that writes the name otherwise.
        name = f"{normalize(company)}|"
        rows = self._db.execute(
            """SELECT DISTINCT jobs.id, jobs.job FROM listings
               JOIN jobs ON jobs.id = listings.job_id
               WHERE listings.source = ? AND substr(jobs.title_key, 1, ?) = ?
                   AND jobs.closed_at IS NULL""",
            (source, len(name), name),
        ).fetchall()
        for row in rows:
            shown_by = pages.get(row["id"], {})
            if source in shown_by:
                continue
            stored = Job.model_validate_json(row["job"])
            if shown_by:  # The company has it on another page of its own, which counts from now on.
                if stored.source == source:
                    self._replace_text(row["id"], next(iter(shown_by.values())))
            elif is_wanted(stored):
                self._db.execute(
                    "UPDATE jobs SET closed_at = CURRENT_TIMESTAMP WHERE id = ?", (row["id"],)
                )
                self._withdraw_approval(row["id"])

    def _save_closing_day(self, job_id: int, job: Job) -> None:
        day = closing_day(job)
        self._db.execute(
            "UPDATE jobs SET closes_on = ? WHERE id = ?", (day.isoformat() if day else None, job_id)
        )

    def _add(self, job: Job, is_only_one: bool) -> tuple[int, bool]:
        """The number of the opening, and whether it is new."""
        if (known := self._known_listing(job)) is not None:
            return known, False
        job_id = self._same_opening_elsewhere(job, is_only_one)
        is_new = job_id is None
        if job_id is None:
            job_id = self._db.execute(
                """INSERT INTO jobs (id, title_key, job) SELECT 1 + MAX(
                       (SELECT COALESCE(MAX(id), 0) FROM jobs),
                       (SELECT COALESCE(MAX(CAST(value AS INTEGER)), 0) FROM meta WHERE key = ?)
                   ), ?, ?""",
                (_NUMBERS_AFTER, title_key(job), job.model_dump_json()),
            ).lastrowid
            assert job_id is not None
            self._note(job_id, "found")
            self._save_closing_day(job_id, job)
        else:
            self._note_listed(job_id, job)
        self._db.execute(
            "INSERT INTO listings VALUES (?, ?, ?)", (listing_keys(job)[0], job.source, job_id)
        )
        return job_id, is_new

    def _note(self, job_id: int, kind: EventKind, detail: EventDetail | None = None) -> None:
        """Remember when it happened. Call it inside the transaction that makes it happen."""
        self._db.execute(
            "INSERT INTO events (job_id, kind, detail) VALUES (?, ?, ?)", (job_id, kind, detail)
        )

    def _known_listing(self, job: Job) -> int | None:
        """The number of its opening, when this very listing was seen before."""
        best, *others = listing_keys(job)
        is_known = bool(
            self._db.execute("SELECT 1 FROM listings WHERE key = ?", (best,)).fetchone()
        ) or any(
            # Stored by its link when no id was known, for example by the first release.
            self._db.execute("UPDATE listings SET key = ? WHERE key = ?", (best, key)).rowcount
            for key in others
        )
        if not is_known:
            return None
        row = self._db.execute("SELECT job_id FROM listings WHERE key = ?", (best,)).fetchone()
        self._note_listed(row["job_id"], job)
        return int(row["job_id"])

    def _sources(self, job_id: int) -> set[str]:
        rows = self._db.execute("SELECT source FROM listings WHERE job_id = ?", (job_id,))
        return {row["source"] for row in rows}

    def _note_listed(self, job_id: int, job: Job) -> None:
        """A source shows it today.

        Search engines go on showing what a company has closed. So once the company's own page is
        known, only such a page says that the opening is still there, opens it again, knows the
        last day, and changes the text.
        """
        if job.source not in FIRST_PARTY:
            if not self._sources(job_id) & FIRST_PARTY:
                self._db.execute(
                    "UPDATE jobs SET seen_at = CURRENT_TIMESTAMP WHERE id = ?", (job_id,)
                )
            return
        row = self._db.execute(
            "SELECT job, status, closed_at FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        stored = Job.model_validate_json(row["job"])
        self._db.execute(
            "UPDATE jobs SET seen_at = CURRENT_TIMESTAMP, closed_at = NULL WHERE id = ?", (job_id,)
        )
        self._save_closing_day(job_id, job)
        if stored.source == job.source:
            is_emptied = bool(stored.description.strip()) and not job.description.strip()
            is_other_text = is_emptied or has_changed(stored, job)
            if job.description.strip():
                self._db.execute("UPDATE jobs SET text_gone_at = NULL WHERE id = ?", (job_id,))
        else:
            is_other_text = row["closed_at"] is not None  # The page with the stored text is gone.
        if is_other_text:
            self._replace_text(job_id, job)

    def _replace_text(self, job_id: int, job: Job) -> None:
        """The company's page says something else now, and what it said before does not count.

        An opening that the student has not seen is judged again. An offer stays an offer, with its
        letter, and needs a new preview. What was skipped or applied to stays as it was.

        A page without any text can be incomplete for a day. That is no reason to judge again, or to
        forget an opening that nobody was asked about. So it is only marked, and there is no draft
        for it until the page has a text again.
        """
        text = (job.model_dump_json(), title_key(job), job_id)
        if job.description.strip():
            self._db.execute(
                """UPDATE jobs SET job = ?, title_key = ?, status = 'new', reason = '',
                       assessment = NULL, decision = NULL, text_gone_at = NULL
                   WHERE id = ? AND status IN ('new', 'rejected')""",
                text,
            )
        else:
            self._db.execute(
                """UPDATE jobs SET text_gone_at = COALESCE(text_gone_at, CURRENT_TIMESTAMP)
                   WHERE id = ? AND status IN ('new', 'rejected')""",
                (job_id,),
            )
        cursor = self._db.execute(
            """UPDATE jobs SET job = ?, title_key = ?, text_gone_at =
                       CASE WHEN ? THEN COALESCE(text_gone_at, CURRENT_TIMESTAMP) END
               WHERE id = ? AND status = 'offered'""",
            (*text[:2], not job.description.strip(), job_id),
        )
        if cursor.rowcount == 1:
            self._note(job_id, "edited")
            self._withdraw_approval(job_id)

    def _withdraw_approval(self, job_id: int) -> None:
        """The button under the preview then creates nothing. It only leads to a new preview."""
        self._db.execute(
            """UPDATE drafts SET content_hash = NULL
               WHERE job_id = ? AND status IN ('draft', 'failed')""",
            (job_id,),
        )

    def was_edited_since(self, job_id: int, kind: Literal["offered", "created"]) -> bool:
        """Whether the company has changed the listing after this happened."""
        row = self._db.execute(
            """SELECT 1 FROM events WHERE job_id = ? AND kind = 'edited' AND id > COALESCE(
                   (SELECT MAX(id) FROM events WHERE job_id = ? AND kind = ?), 0)""",
            (job_id, job_id, kind),
        ).fetchone()
        return row is not None

    def _same_opening_elsewhere(self, job: Job, is_only_one: bool) -> int | None:
        if not title_key(job):
            return None
        rows = self._db.execute(
            "SELECT id, job FROM jobs WHERE title_key = ? ORDER BY id", (title_key(job),)
        ).fetchall()
        for row in rows:
            seen_on = self._sources(row["id"])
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
        return to_job(row) if row else None

    def jobs(self, status: JobStatus) -> list[StoredJob]:
        rows = self._db.execute("SELECT * FROM jobs WHERE status = ? ORDER BY id", (status,))
        return [to_job(row) for row in rows]

    def listing_state(self, job_id: int) -> ListingState:
        row = self._db.execute(
            f"SELECT {LISTING_STATE} AS state FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        state: ListingState = row["state"]
        return state

    def other_jobs(self, job_id: int) -> list[tuple[str, str]]:
        """Company and title of every other opening, whatever became of it."""
        rows = self._db.execute(
            """SELECT DISTINCT json_extract(job, '$.company') AS company,
                      json_extract(job, '$.title') AS title FROM jobs WHERE id != ?""",
            (job_id,),
        )
        return [(row["company"] or "", row["title"]) for row in rows]

    def open_jobs(self) -> list[StoredJob]:
        """Openings with no final answer yet, without those that are no longer listed."""
        rows = self._db.execute(
            f"SELECT * FROM jobs WHERE status = 'new' AND {STILL_LISTED} ORDER BY id"
        )
        return [to_job(row) for row in rows]

    def untold_jobs(self) -> list[StoredJob]:
        """Openings that fit, that the student has not decided about, and that were not told yet."""
        rows = self._db.execute(
            f"""SELECT * FROM jobs WHERE status = 'new' AND {STILL_LISTED}
                AND json_extract(decision, '$.keep') = 1
                AND NOT EXISTS (SELECT 1 FROM events
                                WHERE job_id = jobs.id AND kind = 'notified')
                ORDER BY id"""
        )
        return [to_job(row) for row in rows]

    def note_told(self, job_ids: Iterable[int]) -> None:
        """They stay 'new': the message only told of them, and asked nothing."""
        with self._db:
            for job_id in job_ids:
                self._note(job_id, "notified")

    def set_status(self, job_id: int, status: JobStatus, reason: str = "") -> None:
        with self._db:
            self._db.execute(
                "UPDATE jobs SET status = ?, reason = ? WHERE id = ?", (status, reason, job_id)
            )
            if status == "offered":
                self._note(job_id, "offered")

    def count_recommended(self, job_ids: Iterable[int]) -> int:
        """How many of these the last decision recommends, and the student has not answered."""
        ids = list(job_ids)
        (count,) = self._db.execute(
            f"""SELECT COUNT(*) FROM jobs WHERE id IN ({", ".join("?" * len(ids))})
                AND status IN ('new', 'offered') AND json_extract(decision, '$.keep') = 1
                AND {STILL_LISTED}""",
            ids,
        ).fetchone()
        return int(count)

    def add_search(
        self,
        found: int,
        offered: int,
        failed_sources: int,
        *,
        started_at: datetime | None = None,
        origin: SearchOrigin = "daily",
        listings: int | None = None,
        suitable: int | None = None,
        readings: Sequence[Reading] = (),
    ) -> int:
        """Note a finished search in which at least one source could be read. Returns its number."""
        with self._db:
            number = self._db.execute(
                """INSERT INTO searches (found, offered, failed_sources, started_at, origin,
                       listings, suitable, readings) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    found,
                    offered,
                    failed_sources,
                    _utc(started_at) if started_at else None,
                    origin,
                    listings,
                    suitable,
                    READINGS.dump_json(list(readings)).decode() if readings else None,
                ),
            ).lastrowid
        assert number is not None
        return number

    def note_offers(self, search: int, offered: int) -> None:
        with self._db:
            self._db.execute("UPDATE searches SET offered = ? WHERE id = ?", (offered, search))

    def last_search_at(self) -> datetime | None:
        (at,) = self._db.execute("SELECT MAX(finished_at) FROM searches").fetchone()
        return _moment(at) if at else None

    def search_progress(self) -> SearchProgress | None:
        """Of the search that runs now, or ran last."""
        saved = self.get_meta(_SEARCH_PROGRESS)
        return SearchProgress.model_validate_json(saved) if saved else None

    def claim_search(self, progress: SearchProgress, now: datetime) -> bool:
        """False while another search runs, in this program or in another one."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            other = self.search_progress()
            if other and other.is_running(now):
                return False
            self._db.execute(
                "INSERT OR REPLACE INTO meta VALUES (?, ?)",
                (_SEARCH_PROGRESS, progress.model_dump_json()),
            )
        return True

    def save_progress(self, progress: SearchProgress) -> None:
        """Changes nothing when another search has begun since."""
        with self._db:
            self._db.execute(
                """UPDATE meta SET value = ?
                   WHERE key = ? AND json_extract(value, '$.token') = ?""",
                (progress.model_dump_json(), _SEARCH_PROGRESS, progress.token),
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

    def save_draft(self, job_id: int, letter: Letter, content_hash: str | None) -> bool:
        """Store a new letter; False when the job is closed or Gmail has, or may have, a draft.

        Overwriting that would forget the draft, and the next press would create a second one.
        """
        with self._db:
            cursor = self._db.execute(
                """INSERT INTO drafts (job_id, letter, content_hash)
                   SELECT id, ?, ? FROM jobs WHERE id = ? AND status = 'offered'
                   ON CONFLICT(job_id) DO UPDATE SET recipient = NULL,
                       letter = excluded.letter, content_hash = excluded.content_hash,
                       status = 'draft', message_id = NULL, cv_id = NULL,
                       updated_at = CURRENT_TIMESTAMP
                   WHERE drafts.status IN ('draft', 'failed', 'cancelled')""",
                (letter.model_dump_json(), content_hash, job_id),
            )
            if cursor.rowcount == 1:
                self._note(job_id, "drafted")
        return cursor.rowcount == 1

    def add_cv(
        self,
        kind: CvKind,
        key: str,
        job_id: int | None,
        pages: int | None,
        write: Callable[[int], str],
        digest: str | None = None,
    ) -> CvVersion:
        """`write` gets the new number, saves the file and returns its name.

        If that fails, there is no version either.
        """
        with self._db:
            number = self._db.execute(
                """INSERT INTO cvs (kind, job_id, key, file, pages, digest)
                   VALUES (?, ?, ?, '', ?, ?)""",
                (kind, job_id, key, pages, digest),
            ).lastrowid
            assert number is not None
            self._db.execute("UPDATE cvs SET file = ? WHERE id = ?", (write(number), number))
        version = self.cv(number)
        assert version is not None
        return version

    def set_cv_digest(self, number: int, digest: str) -> None:
        """Only for a version that has none, once its file is known to be what was made."""
        with self._db:
            self._db.execute(
                "UPDATE cvs SET digest = ? WHERE id = ? AND digest IS NULL", (digest, number)
            )

    def cv(self, number: int) -> CvVersion | None:
        row = self._db.execute("SELECT * FROM cvs WHERE id = ?", (number,)).fetchone()
        return CvVersion(**row) if row else None

    def cvs(self) -> list[CvVersion]:
        """The newest first."""
        return [CvVersion(**row) for row in self._db.execute("SELECT * FROM cvs ORDER BY id DESC")]

    def cv_uses(self) -> list[CvUse]:
        """Not those of test mode, which only saves files. The newest first."""
        rows = self._db.execute(
            f"""SELECT cv_id, job_id FROM drafts WHERE cv_id IS NOT NULL AND {IN_GMAIL}
                ORDER BY updated_at DESC, job_id DESC"""
        )
        return [CvUse(**row) for row in rows]

    def delete_cv(self, number: int) -> bool:
        """False when it is in Gmail: then it is the only record of what the company got."""
        with self._db:
            cursor = self._db.execute(
                f"""DELETE FROM cvs WHERE id = ? AND NOT EXISTS
                    (SELECT 1 FROM drafts WHERE cv_id = cvs.id AND {IN_GMAIL})""",
                (number,),
            )
            if cursor.rowcount == 1:
                self._db.execute("UPDATE drafts SET cv_id = NULL WHERE cv_id = ?", (number,))
                self._db.execute(
                    "DELETE FROM meta WHERE key = ? AND value = ?", (CV_IN_USE, str(number))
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

    def claim_draft(
        self,
        job_id: int,
        message_id: int,
        content_hash: str,
        mail_id: str | None = None,
        cv_id: int | None = None,
    ) -> Claim:
        """Move a draft to 'creating' exactly once. Only 'claimed' allows a request to Gmail.

        `mail_id` is the Message-ID of the email. `cv_id` is the version of the CV in it.

        Every condition is in one UPDATE, so nothing can change between checking and claiming:
        - the job is still offered, not skipped or applied to, and one can still apply
        - the draft is open, so a double tap cannot create two. In test mode it stays open, and
          'repeated' means that this email was already saved
        - the button belongs to the newest preview, because an older one must not use a text
          that the student has not seen above that button
        - the email, with its CV, is the one in that preview, for this listing, and goes to Gmail or
          into a file as the preview said. When the company changes or closes the listing, no
          approval is left ('changed' when only this fails, or one can apply no more, or the next)
        - the version of the CV was not deleted a moment ago
        """
        with self._db:
            cursor = self._db.execute(
                f"""UPDATE drafts SET status = 'creating', updated_at = CURRENT_TIMESTAMP,
                       mail_id = ?, cv_id = ?
                   WHERE job_id = ? AND message_id = ? AND status IN ('draft', 'failed')
                     AND content_hash = ?
                     AND EXISTS (SELECT 1 FROM jobs
                                 WHERE jobs.id = drafts.job_id AND jobs.status = 'offered'
                                   AND {STILL_LISTED})
                     AND (? IS NULL OR EXISTS (SELECT 1 FROM cvs WHERE id = ?))""",
                (mail_id, cv_id, job_id, message_id, content_hash, cv_id, cv_id),
            )
            if cursor.rowcount == 1:
                self._note(job_id, "creating")
                return "claimed"
            job, draft = self.job(job_id), self.draft(job_id)
        if draft and draft.is_unclear:
            return "unclear"
        is_open = (
            job is not None
            and job.status == "offered"
            and draft is not None
            and draft.status in {"draft", "failed"}
            and draft.message_id == message_id
        )
        if is_open and draft and draft.approval == _SAVED + content_hash:
            return "repeated"
        return "changed" if is_open else "closed"

    def skip_job(self, job_id: int) -> bool:
        """Close an offer together with its open letter, so no old preview can use it."""
        with self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET status = 'skipped' WHERE id = ? AND status = 'offered'", (job_id,)
            )
            if cursor.rowcount == 1:
                self._cancel_open_draft(job_id)
                self._note(job_id, "skipped")
        return cursor.rowcount == 1

    def cancel_draft(self, job_id: int, message_id: int) -> bool:
        """Cancel the preview the button belongs to. A newer preview stays open."""
        with self._db:
            is_cancelled = self._cancel_open_draft(job_id, message_id)
            if is_cancelled:
                self._note(job_id, "cancelled")
        return is_cancelled

    def _cancel_open_draft(self, job_id: int, message_id: int | None = None) -> bool:
        cursor = self._db.execute(
            """UPDATE drafts SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
               WHERE job_id = ? AND status IN ('draft', 'failed')
                 AND (? IS NULL OR message_id = ?)""",
            (job_id, message_id, message_id),
        )
        return cursor.rowcount == 1

    def mark_created(
        self,
        job_id: int,
        gmail_draft: str | None,
        gmail_message: str | None,
        is_confirmed: bool = False,
    ) -> None:
        """The draft is in Gmail. The job stays open, because nobody has applied yet.

        Without the names, the student has found it there after the program had lost track of it.
        """
        with self._db:
            self._db.execute(
                """UPDATE drafts SET status = 'created', gmail_draft = ?, gmail_message = ?,
                       is_confirmed = ?, updated_at = CURRENT_TIMESTAMP WHERE job_id = ?""",
                (gmail_draft or "unknown", gmail_message, is_confirmed, job_id),
            )
            self._note(job_id, "created", None if gmail_draft else "in_drafts")

    def mark_applied(
        self,
        job_id: int,
        draft_status: Literal["sent", "manual"],
        detail: Literal["in_sent"] | None = None,
    ) -> None:
        """Close the draft and the job together, so a crash cannot leave the job open.

        A draft that may be in Gmail is probably what the student sent, so its CV is still kept.
        """
        with self._db:
            self._db.execute(
                """UPDATE drafts SET status = ?, updated_at = CURRENT_TIMESTAMP,
                       gmail_draft = CASE WHEN status IN ('creating', 'unclear')
                           THEN 'unknown' ELSE gmail_draft END WHERE job_id = ?""",
                (draft_status, job_id),
            )
            self._db.execute("UPDATE jobs SET status = 'applied' WHERE id = ?", (job_id,))
            self._note(job_id, draft_status, detail)

    def set_draft_status(
        self, job_id: int, status: DraftStatus, problem: MailProblem | None = None
    ) -> None:
        with self._db:
            self._db.execute(
                "UPDATE drafts SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE job_id = ?",
                (status, job_id),
            )
            if status in _EVENT_OF:
                self._note(job_id, _EVENT_OF[status], problem)

    def mark_tested(self, job_id: int) -> None:
        """The email was only saved. The letter stays open for a new preview, but not for the button
        that saved it: a second press would look like a second application.
        """
        with self._db:
            self._db.execute(
                """UPDATE drafts SET status = 'draft', updated_at = CURRENT_TIMESTAMP,
                       content_hash = ? || content_hash WHERE job_id = ?""",
                (_SAVED, job_id),
            )
            self._note(job_id, "tested")

    def unclear_drafts(self) -> list[StoredJob]:
        """For the start of the program: no request can be on its way then, only interrupted."""
        for row in self._db.execute("SELECT job_id FROM drafts WHERE status = 'creating'"):
            self.set_draft_status(row["job_id"], "unclear")
        rows = self._db.execute(
            """SELECT jobs.* FROM jobs JOIN drafts ON drafts.job_id = jobs.id
               WHERE drafts.status IN ('unclear', 'unconfirmed') ORDER BY jobs.id"""
        )
        return [to_job(row) for row in rows]

    def sent_applications(self) -> list[SentApplication]:
        """Those that a company may still answer."""
        rows = self._db.execute(
            f"""SELECT jobs.id, drafts.recipient, drafts.mail_id, {APPLIED_AT} AS applied_at,
                      MAX(drafts.updated_at, COALESCE((SELECT MAX(at) FROM events
                          WHERE job_id = jobs.id AND kind IN ('interview', 'waiting')), ''))
                          AS open_since,
                      json_extract(jobs.job, '$.company') AS company,
                      json_extract(jobs.job, '$.title') AS title
               FROM jobs JOIN drafts ON drafts.job_id = jobs.id
               WHERE jobs.status = 'applied' AND COALESCE(jobs.stage, 'interview') = 'interview'
                 AND datetime(drafts.updated_at) >= datetime('now', '-180 days')
               ORDER BY jobs.id"""
        )
        return [
            SentApplication(
                job_id=row["id"],
                company=row["company"],
                title=row["title"],
                recipient=row["recipient"],
                mail_id=row["mail_id"],
                applied_at=_moment(row["applied_at"]),
                open_since=_moment(row["open_since"]),
            )
            for row in rows
        ]

    def applied_jobs(self, limit: int) -> list[StoredJob]:
        """Applications for the student to choose from: open ones first, then the newest."""
        rows = self._db.execute(
            """SELECT jobs.* FROM jobs LEFT JOIN drafts ON drafts.job_id = jobs.id
               WHERE jobs.status = 'applied'
               ORDER BY COALESCE(jobs.stage, 'interview') != 'interview',
                        drafts.updated_at DESC, jobs.id DESC LIMIT ?""",
            (limit,),
        )
        return [to_job(row) for row in rows]

    def knows_reply(self, key: str) -> bool:
        return bool(self._db.execute("SELECT 1 FROM replies WHERE key = ?", (key,)).fetchone())

    def add_reply(
        self,
        key: str,
        kind: ReplyKind,
        received_at: datetime,
        job_id: int | None,
        question: int | None = None,
    ) -> None:
        """Remember an answer. Without a job, it was unclear which application it means.

        `question` is the message that asks the student what the answer means. Without one,
        nothing is open. This never changes the stage of the application.
        """
        at = _utc(received_at)
        with self._db:
            cursor = self._db.execute(
                "INSERT OR IGNORE INTO replies VALUES (?, ?, ?, ?, ?, ?)",
                (key, job_id, kind, at, "open" if question else "settled", question),
            )
            if cursor.rowcount == 1 and job_id is not None:
                self._note(job_id, "answered", kind)
                self._db.execute(
                    "UPDATE events SET at = ? WHERE id = (SELECT MAX(id) FROM events)", (at,)
                )

    def settle_replies(self, job_id: int, message_id: int) -> None:
        """The email of this message changes nothing."""
        with self._db:
            self._settle_replies(job_id, message_id, is_answer=False)

    def _settle_replies(self, job_id: int, message_id: int, is_answer: bool) -> None:
        """The student pressed a button of this message, and has not seen a newer question. What
        was said about an older one stays."""
        self._db.execute(
            """UPDATE replies SET status = ?
               WHERE job_id = ? AND (message_id = ? OR message_id < ? AND status = 'open')""",
            ("settled" if is_answer else "dismissed", job_id, message_id, message_id),
        )

    def set_stage(self, job_id: int, stage: Stage | None, message_id: int) -> bool:
        """None: still waiting for an answer. False when there was no application."""
        with self._db:
            row = self._db.execute(
                "SELECT stage FROM jobs WHERE id = ? AND status = 'applied'", (job_id,)
            ).fetchone()
            if row is None:
                return False
            self._settle_replies(job_id, message_id, is_answer=stage is not None)
            if row["stage"] != stage:
                self._db.execute("UPDATE jobs SET stage = ? WHERE id = ?", (stage, job_id))
                self._note(job_id, stage or "waiting")
            if stage != "interview":
                self._drop_interview(job_id, datetime.now(UTC))
        return True

    # --- The calendar ---

    def ask_time(self, job_id: int, message_id: int, interview_id: int | None = None) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO time_questions VALUES (?, ?, ?)",
                (message_id, job_id, interview_id),
            )

    def asked_about(self, message_id: int) -> tuple[int, int | None] | None:
        """The application whose interview this message asked about, and which one it showed."""
        row = self._db.execute(
            "SELECT job_id, interview_id FROM time_questions WHERE message_id = ?", (message_id,)
        ).fetchone()
        return (row["job_id"], row["interview_id"]) if row else None

    def expect_interview(self, job_id: int) -> None:
        """Another round was announced, after one whose time was known."""
        with self._db:
            last = self._db.execute(f"SELECT ({_LAST_PLAN}) FROM jobs WHERE id = ?", (job_id,))
            if last.fetchone()[0] == "planned":
                self._note(job_id, "interview")

    def plan_interview(
        self,
        job_id: int,
        start: datetime,
        end: datetime,
        place: str,
        now: datetime,
        shown: int | None = None,
    ) -> Interview | None:
        """Set or move the next interview.

        None when the application has no interview to come, or when the student answered a message
        that showed another round (`shown`).
        """
        with self._db:
            row = self._db.execute("SELECT stage FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None or row["stage"] != "interview":
                return None
            # An interview that is over stays, and this is the next round. One that is moved keeps
            # its number, by which another calendar recognizes it.
            planned = self._db.execute(
                "SELECT id FROM interviews WHERE job_id = ? AND ends_at > ?", (job_id, _utc(now))
            ).fetchone()
            if planned and shown not in {None, planned["id"]}:
                return None
            cursor = self._db.execute(
                "INSERT OR REPLACE INTO interviews (id, job_id, starts_at, ends_at, place) "
                "VALUES (?, ?, ?, ?, ?)",
                (planned["id"] if planned else None, job_id, _utc(start), _utc(end), place),
            )
            self._db.execute(
                "UPDATE time_questions SET interview_id = ? "
                "WHERE job_id = ? AND interview_id IS NULL",
                (cursor.lastrowid, job_id),
            )
            self._note(job_id, "planned")
        return next(one for one in self.interviews() if one.id == cursor.lastrowid)

    def drop_interview(self, message_id: int, now: datetime) -> bool:
        """The interview that this message showed does not take place. False when it is over.

        By the message, because a button of the first round must not cancel the second one.
        """
        with self._db:
            row = self._db.execute(
                """SELECT interviews.job_id FROM time_questions
                   JOIN interviews ON interviews.id = interview_id
                   WHERE message_id = ? AND ends_at > ?""",
                (message_id, _utc(now)),
            ).fetchone()
            if row:
                self._drop_interview(row["job_id"], now)
        return row is not None

    def _drop_interview(self, job_id: int, now: datetime) -> None:
        cursor = self._db.execute(
            "DELETE FROM interviews WHERE job_id = ? AND ends_at > ?", (job_id, _utc(now))
        )
        if cursor.rowcount:
            self._note(job_id, "unplanned")

    def interviews(self, after: datetime | None = None) -> list[Interview]:
        """By time. With `after`, only those that are not over then."""
        rows = self._db.execute(
            """SELECT interviews.*, json_extract(jobs.job, '$.title') AS title,
                      json_extract(jobs.job, '$.company') AS company
               FROM interviews JOIN jobs ON jobs.id = interviews.job_id
               WHERE ends_at > ? ORDER BY starts_at, interviews.id""",
            (_utc(after) if after else "",),
        )
        return [
            Interview(
                id=row["id"],
                job_id=row["job_id"],
                title=row["title"],
                company=row["company"],
                start=_moment(row["starts_at"]),
                end=_moment(row["ends_at"]),
                place=row["place"],
                reminded=row["reminded"],
            )
            for row in rows
        ]

    def interviews_without_time(self) -> list[StoredJob]:
        """Applications that led to an interview whose time the student has not entered."""
        rows = self._db.execute(
            f"""SELECT * FROM jobs WHERE stage = 'interview'
                AND ({_LAST_PLAN}) IS NOT 'planned' ORDER BY id DESC"""
        )
        return [to_job(row) for row in rows]

    def set_reminded(self, interview_id: int, hours: int) -> None:
        with self._db:
            self._db.execute(
                "UPDATE interviews SET reminded = ? WHERE id = ?", (hours, interview_id)
            )

    def save_calendar(self, name: str, events: Sequence[CalendarEvent]) -> None:
        """Replace what was imported under this name before."""
        with self._db:
            self._delete_calendar(name)
            self._db.execute("INSERT INTO calendars (name) VALUES (?)", (name,))
            self._db.executemany(
                "INSERT INTO calendar_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        name,
                        event.title,
                        event.place,
                        _utc(event.start),
                        _utc(event.end),
                        event.is_all_day,
                        event.is_busy,
                    )
                    for event in events
                ],
            )

    def delete_calendar(self, name: str) -> bool:
        with self._db:
            return self._delete_calendar(name)

    def _delete_calendar(self, name: str) -> bool:
        self._db.execute("DELETE FROM calendar_events WHERE calendar = ?", (name,))
        return self._db.execute("DELETE FROM calendars WHERE name = ?", (name,)).rowcount > 0

    def calendars(self) -> list[SavedCalendar]:
        rows = self._db.execute(
            """SELECT name, saved_at, COUNT(starts_at) AS events
               FROM calendars LEFT JOIN calendar_events ON calendar = name
               GROUP BY name ORDER BY name"""
        )
        return [SavedCalendar(row["name"], row["saved_at"], row["events"]) for row in rows]

    def calendar_events(
        self, start: datetime | None = None, end: datetime | None = None
    ) -> list[CalendarEvent]:
        """By time: all of them, or those that touch the time between `start` and `end`."""
        rows = self._db.execute(
            """SELECT * FROM calendar_events WHERE ends_at >= ? AND starts_at < ?
               ORDER BY starts_at, ends_at, title""",
            (_utc(start) if start else "", _utc(end) if end else "9999"),
        )
        return [
            CalendarEvent(
                title=row["title"],
                start=_moment(row["starts_at"]),
                end=_moment(row["ends_at"]),
                place=row["place"],
                is_all_day=bool(row["is_all_day"]),
                is_busy=bool(row["is_busy"]),
            )
            for row in rows
        ]

    def count_stages(self) -> dict[str, int]:
        rows = self._db.execute("SELECT stage, COUNT(*) AS n FROM jobs GROUP BY stage")
        return {row["stage"]: row["n"] for row in rows if row["stage"]}

    def reserve_ai_call(
        self,
        operation: Operation,
        model: str,
        now: str,
        since: tuple[str, str],
        limits: CallLimits,
    ) -> int | None:
        """Count a request before it is made; None when a limit is reached.

        Checking and counting are one statement, so two searches at the same moment cannot both
        take the last call. `since` is the start of the day and of the month.
        """
        used = f"""SELECT COUNT(*) FROM ai_calls WHERE {_COUNTED}
                   AND (operation = 'assessment') = (:operation = 'assessment')"""
        with self._db:
            cursor = self._db.execute(
                f"""INSERT INTO ai_calls (started_at, model, operation, status, requests)
                    SELECT :now, :model, :operation, 'started', 1
                    WHERE ({used} AND started_at >= :day) < :per_day
                      AND ({used} AND started_at >= :month) < :per_month""",
                {
                    "now": now,
                    "model": model,
                    "operation": operation,
                    "day": since[0],
                    "month": since[1],
                    "per_day": limits.per_day,
                    "per_month": limits.per_month,
                },
            )
        return cursor.lastrowid if cursor.rowcount == 1 else None

    def finish_ai_call(
        self,
        call_id: int,
        status: CallStatus,
        requests: int = 1,
        tokens: Tokens | None = None,
        cost_usd: float | None = None,
    ) -> None:
        counts = (
            (tokens.input, tokens.output, tokens.cache_read, tokens.cache_write)
            if tokens
            else (None, None, None, None)
        )
        with self._db:
            self._db.execute(
                """UPDATE ai_calls SET status = ?, requests = ?, input_tokens = ?,
                       output_tokens = ?, cache_read_tokens = ?, cache_write_tokens = ?,
                       cost_usd = ? WHERE id = ?""",
                (status, requests, *counts, cost_usd, call_id),
            )

    def ai_usage(
        self, since: str = "", until: str | None = None, operation: Operation | None = None
    ) -> AiUsage:
        row = self._db.execute(
            f"""SELECT
                COALESCE(SUM({_COUNTED} AND operation = 'assessment'), 0) AS assessments,
                COALESCE(SUM({_COUNTED} AND operation != 'assessment'), 0) AS letters,
                COALESCE(SUM(status = 'failed'), 0) AS failed,
                COALESCE(SUM(status = 'cached'), 0) AS cache_hits,
                COALESCE(SUM(requests), 0) AS requests,
                COALESCE(SUM(input_tokens), 0) AS input_tokens,
                COALESCE(SUM(output_tokens), 0) AS output_tokens,
                COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens,
                COALESCE(SUM(cache_write_tokens), 0) AS cache_write_tokens,
                COALESCE(SUM(cost_usd), 0.0) AS cost_usd,
                COALESCE(SUM({_COUNTED} AND cost_usd IS NULL), 0) AS without_cost
                FROM ai_calls WHERE started_at >= ? AND (? IS NULL OR started_at < ?)
                    AND (? IS NULL OR operation = ?)""",
            (since, until, until, operation, operation),
        ).fetchone()
        return AiUsage(
            assessments=row["assessments"],
            letters=row["letters"],
            failed=row["failed"],
            cache_hits=row["cache_hits"],
            requests=row["requests"],
            tokens=Tokens(
                row["input_tokens"],
                row["output_tokens"],
                row["cache_read_tokens"],
                row["cache_write_tokens"],
            ),
            cost_usd=row["cost_usd"],
            without_cost=row["without_cost"],
        )

    def add_cache_hit(self, operation: Operation, model: str, now: str) -> None:
        with self._db:
            self._db.execute(
                """INSERT INTO ai_calls (started_at, model, operation, status, requests)
                   VALUES (?, ?, ?, 'cached', 0)""",
                (now, model, operation),
            )

    def save_answer(self, key: str, answer: str | None) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO ai_answers (key, answer) VALUES (?, ?)", (key, answer)
            )

    def saved_answer(self, key: str) -> SavedAnswer | None:
        row = self._db.execute("SELECT answer FROM ai_answers WHERE key = ?", (key,)).fetchone()
        return SavedAnswer(row["answer"]) if row else None

    def get_meta(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def delete_meta(self, key: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM meta WHERE key = ?", (key,))

    def set_meta(self, key: str, value: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = ?",
                (key, value, value),
            )


def _utc(moment: datetime) -> str:
    """As SQLite's CURRENT_TIMESTAMP writes it, so that both can be compared."""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _moment(stored: str) -> datetime:
    return datetime.fromisoformat(stored).replace(tzinfo=UTC)


def _back_up(path: Path | str, copy_path: Path) -> None:
    """Through a second connection, which sees the file as it was before the update."""
    source, copy = sqlite3.connect(path), sqlite3.connect(copy_path)
    try:
        source.backup(copy)
    finally:
        source.close()
        copy.close()


def to_job(row: sqlite3.Row) -> StoredJob:
    return StoredJob(
        id=row["id"],
        job=Job.model_validate_json(row["job"]),
        status=row["status"],
        assessment=Assessment.model_validate_json(row["assessment"]) if row["assessment"] else None,
        decision=Decision.model_validate_json(row["decision"]) if row["decision"] else None,
        stage=row["stage"],
        is_text_gone=row["text_gone_at"] is not None,
    )


def _to_draft(row: sqlite3.Row) -> Draft:
    return Draft(
        job_id=row["job_id"],
        letter=Letter.model_validate_json(row["letter"]),
        status=row["status"],
        message_id=row["message_id"],
        approval=row["content_hash"],
        gmail_message=row["gmail_message"],
        is_confirmed=bool(row["is_confirmed"]),
    )
