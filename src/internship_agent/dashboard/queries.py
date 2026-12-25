"""What the dashboard asks the database. SQLite itself refuses every write here."""

import sqlite3
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, NamedTuple, get_args

from ..models import EventDetail, MailProblem, Reading, ReplyKind, SearchOrigin, Stage, Workplace
from ..store import (
    APPLIED_AT,
    CALENDAR_FAILED_AT,
    HISTORY_SINCE,
    IN_GMAIL,
    LINKED_CALENDAR,
    LISTING_STATE,
    READINGS,
    REPLIES_FAILED_AT,
    REPLIES_READ_AT,
    SCHEMA_VERSION,
    STILL_LISTED,
    UNCLEAR,
    EventKind,
    JobStatus,
    ListingState,
    Store,
    StoredJob,
    StoreError,
    to_job,
)
from ..text import normalize
from .positions import Position, position_of
from .schemas import ApplicationGroup, ApplicationState

JobSort = Literal["score", "found", "posted", "company"]
ApplicationSort = Literal["changed", "score", "company"]
Order = Literal["asc", "desc"]

# What may be in Gmail comes first, even if the job was skipped after that.
_STATE = f"""CASE
    WHEN {UNCLEAR} THEN 'unclear'
    WHEN drafts.status IN ('creating', 'unconfirmed') THEN drafts.status
    WHEN jobs.status = 'applied' THEN COALESCE(jobs.stage, 'applied')
    WHEN jobs.status = 'skipped' THEN 'skipped'
    WHEN jobs.status != 'offered' THEN NULL
    ELSE COALESCE(drafts.status, 'offered') END"""
_SCORE = "json_extract(jobs.decision, '$.score')"
_HAS_CONFLICT = "COALESCE(json_extract(jobs.decision, '$.has_conflict'), 0)"
# A listing that is closed to the student stands below every other one, whatever its score is, and
# one that is closed to everybody below those.
_BEST_FIRST = f"{_SCORE} - 101 * {_HAS_CONFLICT} - 202 * (({LISTING_STATE}) != 'listed')"
_FOUND_AT = "(SELECT MIN(at) FROM events WHERE job_id = jobs.id AND kind = 'found')"
# A draft is older than the events for applications made before events were recorded.
_CHANGED_AT = """MAX(
    COALESCE((SELECT MAX(at) FROM events WHERE job_id = jobs.id AND kind != 'found'), ''),
    COALESCE(drafts.updated_at, ''))"""
# Without an event, a draft still knows when it was claimed, or when that failed.
_ATTEMPTED_AT = """COALESCE(
    (SELECT MAX(at) FROM events WHERE job_id = jobs.id AND kind IN ('creating', 'sending')),
    CASE WHEN drafts.status IN ('creating', 'unclear', 'unconfirmed', 'failed')
        THEN drafts.updated_at END)"""
_PROBLEM = """(SELECT detail FROM events WHERE job_id = jobs.id AND kind = 'failed'
    ORDER BY id DESC LIMIT 1)"""
# What the newest answer seems to say, as long as the student has not said what it means.
_OPEN_REPLY = """(SELECT kind FROM replies WHERE job_id = jobs.id AND status = 'open'
    ORDER BY received_at DESC LIMIT 1)"""
_TITLE_AND_COMPANY = """normalize(
    json_extract(jobs.job, '$.title') || ' ' || json_extract(jobs.job, '$.company'))"""
_POSITION = "position_of(json_extract(jobs.job, '$.title'))"
_FROM = "FROM jobs LEFT JOIN drafts ON drafts.job_id = jobs.id"
_COLUMNS = f"""jobs.*, {LISTING_STATE} AS listing, {_STATE} AS state,
    {_FOUND_AT} AS found_at, {_CHANGED_AT} AS changed_at,
    {_ATTEMPTED_AT} AS attempted_at, {_PROBLEM} AS problem, {_OPEN_REPLY} AS open_reply,
    drafts.job_id IS NOT NULL AS has_draft, drafts.recipient IS NOT NULL AS has_recipient,
    CASE WHEN {IN_GMAIL} THEN drafts.cv_id END AS cv_id"""
# Still possible, and recommended: listed, and neither answered nor ruled out.
_OPEN_MATCH = f"""jobs.status IN ('new', 'offered') 
    AND COALESCE(drafts.status, '') NOT IN ('creating', 'unclear', 'unconfirmed')
    AND json_extract(jobs.decision, '$.keep') = 1 AND {STILL_LISTED}"""
_POSSIBLE = f"""jobs.status != 'skipped' AND jobs.decision IS NOT NULL
    AND {_HAS_CONFLICT} = 0 AND {STILL_LISTED}"""

_MOST_OPEN = 500  # on one page, which nobody would read to the end
# As `place_of` in workplace.py.
_WORKPLACE = """COALESCE(json_extract(jobs.decision, '$.workplace'),
    CASE json_extract(jobs.job, '$.is_remote') WHEN 1 THEN 'remote' ELSE 'office' END)"""

_JOB_SORTS: dict[JobSort, str] = {
    "score": _BEST_FIRST,
    "found": "found_at",
    "posted": "datetime(json_extract(jobs.job, '$.posted_at'))",
    "company": "NULLIF(normalize(json_extract(jobs.job, '$.company')), '')",
}
_APPLICATION_SORTS: dict[ApplicationSort, str] = {
    "changed": "NULLIF(changed_at, '')",
    "score": _SCORE,
    "company": _JOB_SORTS["company"],
}


@dataclass(frozen=True)
class JobRow:
    stored: StoredJob
    listing: ListingState
    closes_on: date | None
    application: ApplicationState | None
    found_at: str | None
    changed_at: str | None
    attempted_at: str | None
    problem: MailProblem | None
    open_reply: ReplyKind | None
    has_draft: bool
    has_recipient: bool
    cv_id: int | None  # the version of the CV in the draft, once there is one


class Moment(NamedTuple):
    kind: str
    at: str


@dataclass(frozen=True)
class CourseRow:
    """How far one listing got. The last five say something only about an application."""

    id: int
    title: str
    company: str
    source: str
    is_suggested: bool
    has_letter: bool
    applied_at: str | None
    stage: Stage | None
    had_interview: bool
    answered_at: str | None
    has_open_reply: bool


@dataclass(frozen=True)
class EventRow:
    kind: EventKind
    at: str
    job_id: int
    title: str
    company: str
    detail: EventDetail | None


@dataclass(frozen=True)
class SearchRow:
    """The last five are not known of searches before version 8 of the database."""

    id: int
    finished_at: str
    found: int  # new openings
    offered: int
    failed_sources: int
    started_at: str | None
    origin: SearchOrigin | None
    listings: int | None
    suitable: int | None
    readings: list[Reading] | None


@dataclass(frozen=True)
class Page:
    number: int
    size: int


_EVERYTHING = Page(1, -1)  # SQLite reads a negative limit as none


class ReadOnlyStore(Store):
    """The agent's database, opened so that it cannot be changed or created."""

    def _connect(self, path: Path | str) -> sqlite3.Connection:
        if path == ":memory:":
            db = sqlite3.connect(path, check_same_thread=False)
        else:
            # FastAPI may open and use the connection on two threads, but never at the same time.
            uri = f"{Path(path).resolve().as_uri()}?mode=ro"
            db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        db.create_function("normalize", 1, normalize, deterministic=True)
        db.create_function("position_of", 1, position_of, deterministic=True)
        return db

    def _prepare_schema(self, path: Path | str) -> None:
        if path == ":memory:":  # An empty one, for the time before the first search.
            super()._prepare_schema(path)
        elif self._db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            raise StoreError("The database belongs to another version. Restart the dashboard.")
        # One transaction for the whole answer, so its numbers agree with each other.
        self._db.execute("BEGIN")

    def find_jobs(
        self,
        page: Page,
        text: str = "",
        statuses: Sequence[JobStatus] = (),
        workplace: Workplace | None = None,
        location: str | None = None,
        min_score: int | None = None,
        position: Position | None = None,
        sort: JobSort = "score",
        order: Order = "desc",
        only_open_matches: bool = False,
    ) -> tuple[list[JobRow], int]:
        where, values = _text_filter(text)
        if only_open_matches:
            where.append(_OPEN_MATCH)
        if statuses:
            where.append(f"jobs.status IN ({_marks(statuses)})")
            values += statuses
        if workplace is not None:
            where.append(f"{_WORKPLACE} = ?")
            values.append(workplace)
        if location is not None:
            where.append("json_extract(jobs.job, '$.location') = ?")
            values.append(location)
        if min_score is not None:
            where.append(f"{_SCORE} >= ?")
            values.append(min_score)
        if position is not None:
            where.append(f"{_POSITION} = ?")
            values.append(position)
        return self._page(where, values, _JOB_SORTS[sort], order, page)

    def open_matches(self) -> list[JobRow]:
        return self.find_jobs(Page(1, _MOST_OPEN), only_open_matches=True)[0]

    def possible_jobs(self) -> list[JobRow]:
        """Still listed, not skipped, and ruled out by nothing but perhaps the score."""
        return self._page([_POSSIBLE], [], _SCORE, "desc", _EVERYTHING)[0]

    def find_applications(
        self,
        page: Page,
        text: str = "",
        states: Sequence[ApplicationState] = (),
        sort: ApplicationSort = "changed",
        order: Order = "desc",
        group: ApplicationGroup | None = None,
    ) -> tuple[list[JobRow], int]:
        where, values = _text_filter(text)
        where.append("state IS NOT NULL")
        if group == "submitted":
            where.append("jobs.status = 'applied'")
        elif group == "open_reply":
            where.append(f"{_OPEN_REPLY} IS NOT NULL")
        if states:
            where.append(f"state IN ({_marks(states)})")
            values += states
        return self._page(where, values, _APPLICATION_SORTS[sort], order, page)

    def letters(self) -> list[JobRow]:
        """Listings that a letter was written for, the newest first."""
        return self._page(["drafts.job_id IS NOT NULL"], [], "changed_at", "desc", _EVERYTHING)[0]

    def _page(
        self, where: list[str], values: list[object], sort: str, order: Order, page: Page
    ) -> tuple[list[JobRow], int]:
        """Every piece of SQL comes from this module. What the visitor typed is only in `values`."""
        condition = " AND ".join(where) or "1"
        total = self._db.execute(
            f"SELECT COUNT(*) FROM (SELECT {_STATE} AS state {_FROM} WHERE {condition})", values
        ).fetchone()[0]
        # Unknown values last in both directions. Ids grow with time, so they settle a tie.
        rows = self._db.execute(
            f"""SELECT {_COLUMNS} {_FROM} WHERE {condition}
                ORDER BY {sort} IS NULL, {sort} {"ASC" if order == "asc" else "DESC"}, jobs.id DESC
                LIMIT ? OFFSET ?""",
            [*values, page.size, (page.number - 1) * page.size],
        ).fetchall()
        return [_to_row(row) for row in rows], total

    def job_row(self, job_id: int) -> JobRow | None:
        row = self._db.execute(f"SELECT {_COLUMNS} {_FROM} WHERE jobs.id = ?", (job_id,)).fetchone()
        return _to_row(row) if row else None

    def sources_of(self, job_id: int) -> list[str]:
        rows = self._db.execute(
            "SELECT DISTINCT source FROM listings WHERE job_id = ? ORDER BY source", (job_id,)
        )
        return [row["source"] for row in rows]

    def events_of(self, job_id: int) -> list[EventRow]:
        return self._events("WHERE events.job_id = ? ORDER BY events.at, events.id", (job_id,))

    def recent_events(self, limit: int) -> list[EventRow]:
        """Without 'found', which a search reports once for all its listings."""
        return self._events(
            "WHERE kind != 'found' ORDER BY events.at DESC, events.id DESC LIMIT ?", (limit,)
        )

    def _events(self, condition: str, values: tuple[object, ...]) -> list[EventRow]:
        rows = self._db.execute(
            f"""SELECT kind, at, job_id, detail, json_extract(jobs.job, '$.title') AS title,
                       json_extract(jobs.job, '$.company') AS company
                FROM events JOIN jobs ON jobs.id = events.job_id {condition}""",
            values,
        )
        return [EventRow(**row) for row in rows]

    def recent_searches(self, limit: int) -> list[SearchRow]:
        rows = self._db.execute(
            """SELECT id, finished_at, found, offered, failed_sources, started_at, origin, listings,
                      suitable, readings FROM searches ORDER BY id DESC LIMIT ?""",
            (limit,),
        )
        return [_to_search(row) for row in rows]

    def newest_jobs(self, limit: int) -> list[JobRow]:
        """By id, because that order is right even when the time was not recorded."""
        rows = self._db.execute(
            f"SELECT {_COLUMNS} {_FROM} ORDER BY jobs.id DESC LIMIT ?", (limit,)
        )
        return [_to_row(row) for row in rows]

    def count_by_state(self) -> dict[ApplicationState, int]:
        rows = self._db.execute(f"SELECT {_STATE} AS state, COUNT(*) AS n {_FROM} GROUP BY state")
        counts = {row["state"]: row["n"] for row in rows}
        return {state: counts.get(state, 0) for state in get_args(ApplicationState)}

    def count_applied_since(self, since: str) -> int:
        row = self._db.execute(
            f"SELECT COUNT(*) {_FROM} WHERE jobs.status = 'applied' AND {APPLIED_AT} >= ?",
            (since,),
        ).fetchone()
        return int(row[0])

    def locations(self) -> list[tuple[str, int]]:
        rows = self._db.execute(
            """SELECT json_extract(job, '$.location') AS location, COUNT(*) AS n FROM jobs
               WHERE location != '' GROUP BY location ORDER BY n DESC, location"""
        )
        return [(row["location"], row["n"]) for row in rows]

    def positions(self) -> list[tuple[Position, int]]:
        """The most common first, and what no rule could name at the end."""
        rows = self._db.execute(
            f"""SELECT {_POSITION} AS position, COUNT(*) AS n FROM jobs
                GROUP BY position ORDER BY position = 'other', n DESC, position"""
        )
        return [(row["position"], row["n"]) for row in rows]

    def courses(self) -> list[CourseRow]:
        """Every listing that was ever found, in this order."""
        notes = self._moments(
            """SELECT job_id, kind, at FROM events
               WHERE kind IN ('interview', 'job_offer', 'rejection', 'waiting') ORDER BY id"""
        )
        emails = self._moments(
            """SELECT job_id, kind, received_at AS at FROM replies
               WHERE status = 'settled' AND kind NOT IN ('received', 'undelivered') ORDER BY at"""
        )
        rows = self._db.execute(
            f"""SELECT jobs.id, json_extract(jobs.job, '$.title') AS title,
                       json_extract(jobs.job, '$.company') AS company,
                       json_extract(jobs.job, '$.source') AS source,
                       {_STATE} IS NOT NULL AS is_suggested,
                       drafts.job_id IS NOT NULL AS has_letter,
                       CASE jobs.status WHEN 'applied' THEN {APPLIED_AT} END AS applied_at,
                       jobs.stage, {_OPEN_REPLY} IS NOT NULL AS has_open_reply
                {_FROM} ORDER BY jobs.id"""
        )
        return [
            CourseRow(
                id=row["id"],
                title=row["title"],
                company=row["company"],
                source=row["source"],
                is_suggested=bool(row["is_suggested"]),
                has_letter=bool(row["has_letter"]),
                applied_at=row["applied_at"],
                stage=row["stage"],
                had_interview=any(
                    note.kind == "interview" for note in _that_hold(notes[row["id"]])
                ),
                answered_at=_answered_at(notes[row["id"]], emails[row["id"]]),
                has_open_reply=bool(row["has_open_reply"]),
            )
            for row in rows
        ]

    def _moments(self, query: str) -> dict[int, list[Moment]]:
        """What happened to each application, in the order of the query."""
        moments: dict[int, list[Moment]] = defaultdict(list)
        for row in self._db.execute(query):
            moments[row["job_id"]].append(Moment(row["kind"], row["at"]))
        return moments

    def first_times(self, kind: Literal["found", "offered"], since: str = "") -> list[str]:
        """When this happened first to each opening, from a moment on."""
        rows = self._db.execute(
            """SELECT MIN(at) AS first FROM events WHERE kind = ?
               GROUP BY job_id HAVING first >= ? ORDER BY first""",
            (kind, since),
        )
        return [row["first"] for row in rows]

    def first_found(self) -> str | None:
        row = self._db.execute("SELECT MIN(at) FROM events WHERE kind = 'found'").fetchone()
        return str(row[0]) if row[0] else None

    def last_event(self, kinds: Sequence[EventKind]) -> EventRow | None:
        events = self._events(
            f"WHERE kind IN ({_marks(kinds)}) ORDER BY events.id DESC LIMIT 1", tuple(kinds)
        )
        return events[0] if events else None

    def last_mail_result(self) -> EventRow | None:
        """The newest event that says whether Gmail could be reached."""
        events = self._events(
            """WHERE (kind IN ('created', 'sent') AND detail IS NULL)
                  OR (kind = 'failed' AND detail IN
                      ('login', 'account', 'connection', 'recipient', 'refused'))
               ORDER BY events.id DESC LIMIT 1""",
            (),
        )
        return events[0] if events else None

    def last_inbox_result(self) -> tuple[bool, str] | None:
        """Whether the inbox could be read when the agent last looked for answers, and when."""
        if failed_at := self.get_meta(REPLIES_FAILED_AT):
            return False, failed_at
        read_at = self.get_meta(REPLIES_READ_AT)
        return (True, read_at) if read_at else None

    def last_calendar_result(self) -> tuple[bool, str] | None:
        """The same for the calendar link."""
        if failed_at := self.get_meta(CALENDAR_FAILED_AT):
            return False, failed_at
        saved = (one.saved_at for one in self.calendars() if one.name == LINKED_CALENDAR)
        return next(((True, f"{at}+00:00") for at in saved), None)

    def last_ai_result(self) -> tuple[bool, str] | None:
        """Whether the newest finished request worked, and when it was made."""
        row = self._db.execute(
            """SELECT status = 'ok' AS worked, started_at FROM ai_calls
               WHERE status IN ('ok', 'failed') ORDER BY id DESC LIMIT 1"""
        ).fetchone()
        return (bool(row["worked"]), row["started_at"]) if row else None

    def history_since(self) -> str | None:
        """None when the database recorded everything from its first day."""
        return self.get_meta(HISTORY_SINCE)


def _that_hold(notes: Sequence[Moment]) -> Sequence[Moment]:
    """What the student noted, without what "still waiting" took back."""
    last = max((n for n, note in enumerate(notes) if note.kind == "waiting"), default=-1)
    return notes[last + 1 :]


def _answered_at(notes: Sequence[Moment], emails: Sequence[Moment]) -> str | None:
    """When the company wrote what the first note says.

    That is the first email that seemed to say it, or else the newest one that the student had read.
    Without such an email, only the time of the note is known.
    """
    held = _that_hold(notes)
    if not held:
        return None
    first = held[0]
    waited = max((note.at for note in notes if note.kind == "waiting"), default="")
    possible = [email for email in emails if waited < email.at <= first.at]
    agreeing = [email.at for email in possible if email.kind == first.kind]
    return (agreeing or [email.at for email in possible[-1:]] or [first.at])[0]


def _text_filter(text: str) -> tuple[list[str], list[object]]:
    words = normalize(text).split()
    return [f"instr({_TITLE_AND_COMPANY}, ?) > 0"] * len(words), list(words)


def _marks(values: Sequence[object]) -> str:
    return ", ".join("?" * len(values))


def _to_search(row: sqlite3.Row) -> SearchRow:
    readings = READINGS.validate_json(row["readings"]) if row["readings"] else None
    return SearchRow(**{**row, "readings": readings})


def _to_row(row: sqlite3.Row) -> JobRow:
    return JobRow(
        stored=to_job(row),
        listing=row["listing"],
        closes_on=date.fromisoformat(row["closes_on"]) if row["closes_on"] else None,
        application=row["state"],
        found_at=row["found_at"],
        changed_at=row["changed_at"] or None,
        attempted_at=row["attempted_at"],
        problem=row["problem"],
        open_reply=row["open_reply"],
        has_draft=bool(row["has_draft"]),
        has_recipient=bool(row["has_recipient"]),
        cv_id=row["cv_id"],
    )
