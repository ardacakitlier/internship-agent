"""What the dashboard asks the database. SQLite itself refuses every write here."""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from ..store import (
    HISTORY_SINCE,
    SCHEMA_VERSION,
    EventKind,
    JobStatus,
    Store,
    StoredJob,
    StoreError,
    to_job,
)
from ..text import normalize
from .schemas import ApplicationState

JobSort = Literal["score", "found", "posted", "company"]
ApplicationSort = Literal["changed", "score", "company"]
Order = Literal["asc", "desc"]

# A draft that is being sent comes first: it may have left even if the job was skipped after that.
_STATE = """CASE
    WHEN drafts.status = 'sending' THEN 'sending'
    WHEN jobs.status IN ('applied', 'skipped') THEN jobs.status
    WHEN jobs.status != 'offered' THEN NULL
    ELSE COALESCE(drafts.status, 'offered') END"""
_SCORE = "json_extract(jobs.decision, '$.score')"
_FOUND_AT = "(SELECT MIN(at) FROM events WHERE job_id = jobs.id AND kind = 'found')"
# A draft is older than the events for applications made before events were recorded.
_CHANGED_AT = """MAX(
    COALESCE((SELECT MAX(at) FROM events WHERE job_id = jobs.id AND kind != 'found'), ''),
    COALESCE(drafts.updated_at, ''))"""
_TITLE_AND_COMPANY = """normalize(
    json_extract(jobs.job, '$.title') || ' ' || json_extract(jobs.job, '$.company'))"""
_FROM = "FROM jobs LEFT JOIN drafts ON drafts.job_id = jobs.id"
_COLUMNS = f"""jobs.*, {_STATE} AS state, {_FOUND_AT} AS found_at, {_CHANGED_AT} AS changed_at,
    drafts.job_id IS NOT NULL AS has_draft, drafts.recipient IS NOT NULL AS has_recipient"""
# Still possible, and recommended: neither answered nor ruled out.
_OPEN_MATCH = """jobs.status IN ('new', 'offered') AND COALESCE(drafts.status, '') != 'sending'
    AND json_extract(jobs.decision, '$.keep') = 1"""

_JOB_SORTS: dict[JobSort, str] = {
    "score": _SCORE,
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
    application: ApplicationState | None
    found_at: str | None
    changed_at: str | None
    has_draft: bool
    has_recipient: bool


@dataclass(frozen=True)
class EventRow:
    kind: EventKind
    at: str
    job_id: int
    title: str
    company: str


@dataclass(frozen=True)
class SearchRow:
    finished_at: str
    found: int
    offered: int
    failed_sources: int


@dataclass(frozen=True)
class Page:
    number: int
    size: int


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
        is_remote: bool | None = None,
        location: str | None = None,
        min_score: int | None = None,
        sort: JobSort = "score",
        order: Order = "desc",
    ) -> tuple[list[JobRow], int]:
        where, values = _text_filter(text)
        if statuses:
            where.append(f"jobs.status IN ({_marks(statuses)})")
            values += statuses
        if is_remote is not None:
            where.append("json_extract(jobs.job, '$.is_remote') = ?")
            values.append(int(is_remote))
        if location is not None:
            where.append("json_extract(jobs.job, '$.location') = ?")
            values.append(location)
        if min_score is not None:
            where.append(f"{_SCORE} >= ?")
            values.append(min_score)
        return self._page(where, values, _JOB_SORTS[sort], order, page)

    def find_applications(
        self,
        page: Page,
        text: str = "",
        states: Sequence[ApplicationState] = (),
        sort: ApplicationSort = "changed",
        order: Order = "desc",
    ) -> tuple[list[JobRow], int]:
        where, values = _text_filter(text)
        where.append("state IS NOT NULL")
        if states:
            where.append(f"state IN ({_marks(states)})")
            values += states
        return self._page(where, values, _APPLICATION_SORTS[sort], order, page)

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
        return self._events("WHERE events.job_id = ? ORDER BY events.id", (job_id,))

    def recent_events(self, limit: int) -> list[EventRow]:
        """Without 'found', which a search reports once for all its listings."""
        return self._events(
            "WHERE kind != 'found' ORDER BY events.at DESC, events.id DESC LIMIT ?", (limit,)
        )

    def _events(self, condition: str, values: tuple[object, ...]) -> list[EventRow]:
        rows = self._db.execute(
            f"""SELECT kind, at, job_id, json_extract(jobs.job, '$.title') AS title,
                       json_extract(jobs.job, '$.company') AS company
                FROM events JOIN jobs ON jobs.id = events.job_id {condition}""",
            values,
        )
        return [EventRow(**row) for row in rows]

    def recent_searches(self, limit: int) -> list[SearchRow]:
        rows = self._db.execute(
            """SELECT finished_at, found, offered, failed_sources FROM searches
               ORDER BY id DESC LIMIT ?""",
            (limit,),
        )
        return [SearchRow(**row) for row in rows]

    def top_matches(self, limit: int) -> list[JobRow]:
        rows = self._db.execute(
            f"""SELECT {_COLUMNS} {_FROM} WHERE {_OPEN_MATCH}
                ORDER BY {_SCORE} DESC, jobs.id DESC LIMIT ?""",
            (limit,),
        )
        return [_to_row(row) for row in rows]

    def count_matches(self, min_score: int) -> int:
        """Open listings that are recommended and reach a score."""
        row = self._db.execute(
            f"SELECT COUNT(*) {_FROM} WHERE {_OPEN_MATCH} AND {_SCORE} >= ?", (min_score,)
        ).fetchone()
        return int(row[0])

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
            f"SELECT COUNT(*) {_FROM} WHERE jobs.status = 'applied' AND drafts.updated_at >= ?",
            (since,),
        ).fetchone()
        return int(row[0])

    def locations(self) -> list[tuple[str, int]]:
        rows = self._db.execute(
            """SELECT json_extract(job, '$.location') AS location, COUNT(*) AS n FROM jobs
               WHERE location != '' GROUP BY location ORDER BY n DESC, location"""
        )
        return [(row["location"], row["n"]) for row in rows]

    def found_since(self, since: str) -> list[str]:
        """When each opening was first seen, from a moment on."""
        rows = self._db.execute(
            "SELECT at FROM events WHERE kind = 'found' AND at >= ? ORDER BY at", (since,)
        )
        return [row["at"] for row in rows]

    def first_found(self) -> str | None:
        row = self._db.execute("SELECT MIN(at) FROM events WHERE kind = 'found'").fetchone()
        return str(row[0]) if row[0] else None

    def history_since(self) -> str | None:
        """None when the database recorded everything from its first day."""
        return self.get_meta(HISTORY_SINCE)


def _text_filter(text: str) -> tuple[list[str], list[object]]:
    words = normalize(text).split()
    return [f"instr({_TITLE_AND_COMPANY}, ?) > 0"] * len(words), list(words)


def _marks(values: Sequence[object]) -> str:
    return ", ".join("?" * len(values))


def _to_row(row: sqlite3.Row) -> JobRow:
    return JobRow(
        stored=to_job(row),
        application=row["state"],
        found_at=row["found_at"],
        changed_at=row["changed_at"] or None,
        has_draft=bool(row["has_draft"]),
        has_recipient=bool(row["has_recipient"]),
    )
