"""A database written by the first release must open without losing or repeating anything."""

import hashlib
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from internship_agent.models import Letter
from internship_agent.store import HISTORY_SINCE, SCHEMA_VERSION, Store, StoreError
from internship_agent.text import normalize
from tests_support import (
    WITHOUT_VERSION_5,
    WITHOUT_VERSION_6,
    WITHOUT_VERSION_7,
    WITHOUT_VERSION_9,
    WITHOUT_VERSION_10,
    WITHOUT_VERSION_11,
    content,
    lost,
)

# Copied from the first release (commit 5135174). Do not update it.
VERSION_0 = """
CREATE TABLE jobs (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    job TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    reason TEXT NOT NULL DEFAULT '',
    assessment TEXT,
    decision TEXT,
    seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE drafts (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    recipient TEXT,
    letter TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    message_id INTEGER,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
ASHBY = "https://jobs.ashbyhq.com/acme/"
UUID_A = "418a8f32-1658-47d9-9450-ed3a6e947215"
UUID_B = "cffe3bcc-9a6c-41ef-b35c-379be6966fb9"


def old_fingerprint(job) -> str:
    title = f"{normalize(job.company)}|{normalize(job.title)}"
    return hashlib.sha256((title if job.company else job.url).encode()).hexdigest()[:16]


@pytest.fixture
def old_jobs(make_job):
    return [
        make_job(source="ashby", url=ASHBY + UUID_A),
        make_job(source="greenhouse", title="Data Intern", url="https://acme.example/careers"),
        make_job(
            source="linkedin.com alert", company="", url="https://www.linkedin.com/jobs/view/7"
        ),
        # The title of the first listing was edited later, and the first release stored it twice.
        make_job(source="ashby", url=ASHBY + UUID_A, title="Python Intern (hybrid)"),
    ]


@pytest.fixture
def old_database(tmp_path: Path, old_jobs) -> Path:
    path = tmp_path / "agent.db"
    db = sqlite3.connect(path)
    db.executescript(VERSION_0)
    for job, status in zip(old_jobs, ("offered", "skipped", "applied", "rejected"), strict=True):
        row = job.model_dump(mode="json", exclude={"provider_id", "team"})
        db.execute(
            "INSERT INTO jobs (id, fingerprint, job, status, reason) VALUES (?, ?, ?, ?, 'why')",
            (
                10 + old_jobs.index(job),
                old_fingerprint(job),
                type(job).model_validate(row).model_dump_json(exclude={"provider_id", "team"}),
                status,
            ),
        )
    letter = Letter(subject="S", body="B").model_dump_json()
    db.execute(
        "INSERT INTO drafts VALUES (10, 'jobs@example.com', ?, 'draft', 77, 'then')", (letter,)
    )
    db.execute("INSERT INTO meta VALUES ('last_run', '2026-12-22')")
    db.commit()
    db.close()
    return path


def test_everything_is_kept(old_database: Path, old_jobs) -> None:
    store = Store(old_database)
    assert [store.job(n).status for n in (10, 11, 12, 13)] == [
        "offered",
        "skipped",
        "applied",
        "rejected",
    ]
    assert store.job(10).job == old_jobs[0]
    draft = store.draft_by_message(77)
    assert (draft.job_id, draft.letter.subject) == (10, "S")
    assert store.get_meta("last_run") == "2026-12-22"


def test_known_jobs_are_not_offered_again(old_database: Path, old_jobs) -> None:
    store = Store(old_database)
    assert store.add_jobs(old_jobs) == 0
    # This one had no id in its link. Now the id comes from the API and replaces the link.
    with_id = old_jobs[1].model_copy(update={"provider_id": "greenhouse:9"})
    assert not store.add_job(with_id)
    assert not store.add_job(with_id.model_copy(update={"title": "Edited title"}))


def test_an_opening_hidden_by_the_old_rule_is_found(old_database: Path, make_job) -> None:
    assert Store(old_database).add_job(make_job(source="ashby", url=ASHBY + UUID_B))


def test_result_equals_a_new_database(old_database: Path, tmp_path: Path) -> None:
    def schema(path: Path) -> list[tuple]:
        Store(path).close()
        db = sqlite3.connect(path)
        rows = db.execute("SELECT type, name, tbl_name FROM sqlite_master ORDER BY name").fetchall()
        for table in ("jobs", "drafts", "listings", "meta"):
            rows += db.execute(f"PRAGMA table_info({table})").fetchall()
            rows += db.execute(f"PRAGMA foreign_key_list({table})").fetchall()
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
        db.close()
        return rows

    assert schema(old_database) == schema(tmp_path / "new.db")


def test_the_old_file_is_backed_up_once(old_database: Path) -> None:
    before = sqlite3.connect(old_database)
    dump = list(before.iterdump())
    before.close()
    Store(old_database).close()
    backup = old_database.with_name("agent.db.v0.bak")
    saved = sqlite3.connect(backup)
    assert list(saved.iterdump()) == dump
    saved.close()
    backup.unlink()
    Store(old_database).close()
    assert not backup.exists(), "a current database is not migrated again"


def test_a_failed_migration_changes_nothing(old_database: Path) -> None:
    db = sqlite3.connect(old_database)
    db.execute("INSERT INTO jobs (id, fingerprint, job) VALUES (99, 'x', 'not json')")
    db.commit()
    dump = list(db.iterdump())
    db.close()
    with pytest.raises(ValueError, match="JSON"):
        Store(old_database)
    db = sqlite3.connect(old_database)
    assert list(db.iterdump()) == dump
    assert db.execute("PRAGMA user_version").fetchone() == (0,)
    db.close()


def test_a_newer_database_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "agent.db"
    Store(path).close()
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(StoreError, match="newer version"):
        Store(path)


def test_an_old_preview_needs_a_new_one(old_database: Path) -> None:
    """The first release did not record which CV a preview was made with."""
    store = Store(old_database)
    assert store.claim_draft(10, 77, "any") == "changed"


def test_a_phase_1_database_only_gains_tables_and_columns(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.close()
    db = sqlite3.connect(path)
    db.executescript(WITHOUT_VERSION_5)
    db.executescript("DROP TABLE ai_calls; DROP TABLE ai_answers; PRAGMA user_version = 1")
    before = list(db.iterdump())
    rows = content(db)
    db.close()

    store = Store(path)
    assert store.job(1).status == "offered"
    assert store.ai_usage("").requests == 0
    store.close()
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
    assert lost(rows, content(db)) == []
    db.close()
    backup = sqlite3.connect(tmp_path / "agent.db.v1.bak")
    assert list(backup.iterdump()) == before
    backup.close()


def test_a_version_4_database_keeps_its_applications(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.save_draft(1, Letter(subject="S", body="B"), "hash")
    store.mark_applied(1, "sent")
    store.close()
    db = sqlite3.connect(path)
    # That version still filled in a recipient, and answers are recognized by it.
    db.execute("UPDATE drafts SET recipient = 'jobs@example.com'")
    db.commit()
    db.executescript(f"{WITHOUT_VERSION_5} PRAGMA user_version = 4")
    db.close()

    store = Store(path)
    assert (store.job(1).status, store.job(1).stage) == ("applied", None)
    (sent,) = store.sent_applications()
    assert (sent.job_id, sent.recipient, sent.mail_id) == (1, "jobs@example.com", None)
    assert store.set_stage(1, "interview", 1)
    store.close()
    assert (tmp_path / "agent.db.v4.bak").exists()


def test_a_version_5_database_gets_a_calendar_and_keeps_the_rest(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.mark_applied(1, "sent")
    store.set_stage(1, "interview", 1)
    store.add_reply("key", "interview", datetime(2026, 12, 1, tzinfo=UTC), 1)
    store.close()
    db = sqlite3.connect(path)
    db.executescript(f"{WITHOUT_VERSION_6} PRAGMA user_version = 5")
    before = content(db)
    db.close()

    store = Store(path)
    assert lost(before, content(store._db)) == []
    assert [job.id for job in store.interviews_without_time()] == [1]
    now = datetime(2027, 1, 1, tzinfo=UTC)
    assert store.plan_interview(1, now + timedelta(days=1), now + timedelta(days=2), "", now)
    store.close()
    assert (tmp_path / "agent.db.v5.bak").exists()


def test_a_version_6_database_does_not_know_which_cv_was_sent(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.save_draft(1, Letter(subject="Hello", body="Text"), "hash")
    store.mark_applied(1, "sent")
    store.set_stage(1, "interview", 1)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    assert store.plan_interview(1, now + timedelta(days=1), now + timedelta(days=2), "", now)
    store.close()
    db = sqlite3.connect(path)
    db.executescript(f"{WITHOUT_VERSION_7} PRAGMA user_version = 6")
    before = content(db)
    db.close()

    store = Store(path)
    assert lost(before, content(store._db)) == []
    assert len(store.interviews(now)) == 1
    assert (store.cvs(), store.cv_uses()) == ([], []), "nothing is made up for old applications"
    store.close()
    assert (tmp_path / "agent.db.v6.bak").exists()


def test_a_complete_history_stays_complete_after_an_update(tmp_path: Path) -> None:
    path = tmp_path / "agent.db"
    Store(path).close()
    db = sqlite3.connect(path)
    db.executescript(f"{WITHOUT_VERSION_6} PRAGMA user_version = 5")
    db.close()
    store = Store(path)
    assert store.get_meta(HISTORY_SINCE) is None, "only an update from before the history sets it"
    store.close()


def test_two_commands_can_update_the_database_at_once(old_database: Path) -> None:
    together = threading.Barrier(4)
    failures: list[Exception] = []

    def program() -> None:
        together.wait()
        try:
            Store(old_database).close()
        except Exception as error:
            failures.append(error)

    threads = [threading.Thread(target=program) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failures == []
    backup = sqlite3.connect(old_database.with_name("agent.db.v0.bak"))
    assert backup.execute("PRAGMA user_version").fetchone() == (0,), "not a copy of the new one"
    backup.close()
    store = Store(old_database)
    assert store.job(10).status == "offered"
    store.close()


def test_a_version_8_database_keeps_what_was_sent_and_asks_about_the_rest(
    tmp_path: Path, make_job
) -> None:
    """Emails of older versions stay what they were: sent, or nobody knows. None is a draft."""
    path, letter = tmp_path / "agent.db", Letter(subject="Hello", body="Text")
    store = Store(path)
    states = ("draft", "failed", "sending", "unconfirmed", "sent", "manual", "cancelled")
    for number, state in enumerate(states, 1):
        store.add_job(make_job(title=f"Intern {state}", url=f"https://example.com/{state}"))
        store.set_status(number, "offered")
        store.save_draft(number, letter, "real:hash")
        if state in {"sent", "manual"}:
            store.mark_applied(number, state)
    store.close()
    db = sqlite3.connect(path)
    db.executescript(f"{WITHOUT_VERSION_9} PRAGMA user_version = 8")
    db.executemany("UPDATE drafts SET status = ? WHERE job_id = ?",
                   [(state, number) for number, state in enumerate(states, 1)])  # fmt: skip
    db.commit()
    before, dump = content(db), list(db.iterdump())
    db.close()

    store = Store(path)
    after = [store.draft(number).status for number in range(1, len(states) + 1)]
    assert after == ["unconfirmed" if state == "sending" else state for state in states]
    assert [stored.id for stored in store.unclear_drafts()] == [3, 4]
    assert [one.job_id for one in store.sent_applications()] == [5, 6]
    assert all(store.draft(number).gmail_message is None for number in range(1, len(states) + 1))
    assert {table for table, _, name in lost(before, content(store._db))} <= {"drafts"}
    assert {name for _, _, name in lost(before, content(store._db))} == {"status"}
    store.close()
    backup = sqlite3.connect(tmp_path / "agent.db.v8.bak")
    assert list(backup.iterdump()) == dump
    backup.close()


def test_a_version_9_database_does_not_know_what_was_checked(tmp_path: Path, make_job) -> None:
    """An older draft or CV is never called verified, because nobody has written it down."""
    path, letter = tmp_path / "agent.db", Letter(subject="Hello", body="Text")
    store = Store(path)
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.save_draft(1, letter, "hash")
    store.add_cv("studio", "key", None, 1, lambda number: f"{number}.pdf", "digest")
    store.mark_created(1, "r-1", "m1", is_confirmed=True)
    store.close()
    db = sqlite3.connect(path)
    db.executescript(f"{WITHOUT_VERSION_10} PRAGMA user_version = 9")
    before, dump = content(db), list(db.iterdump())
    db.close()

    store = Store(path)
    assert store._db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    draft, version = store.draft(1), store.cv(1)
    assert (draft.status, draft.gmail_message, draft.is_confirmed) == ("created", "m1", False)
    assert (version.file, version.digest) == ("1.pdf", None)
    assert lost(before, content(store._db)) == []
    store.close()
    backup = sqlite3.connect(tmp_path / "agent.db.v9.bak")
    assert list(backup.iterdump()) == dump
    backup.close()


def test_a_version_10_database_knows_no_page_that_lost_its_text(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.close()
    db = sqlite3.connect(path)
    db.executescript(f"{WITHOUT_VERSION_11} PRAGMA user_version = 10")
    before, dump = content(db), list(db.iterdump())
    db.close()

    store = Store(path)
    assert store._db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert store.job(1).status == "offered" and not store.job(1).is_text_gone
    assert lost(before, content(store._db)) == []
    store.close()
    backup = sqlite3.connect(tmp_path / "agent.db.v10.bak")
    assert list(backup.iterdump()) == dump
    backup.close()
