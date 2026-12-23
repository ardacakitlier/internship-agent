"""When things happen is recorded from now on, and never made up for the past."""

import sqlite3
from pathlib import Path

import pytest

from internship_agent.models import Letter
from internship_agent.pipeline import SearchResult, collect
from internship_agent.sources import SourceError
from internship_agent.sources.career_boards import PartialResult
from internship_agent.store import HISTORY_SINCE, SCHEMA_VERSION, Store
from tests_support import WITHOUT_VERSION_5, content, lost

LETTER = Letter(subject="Hello", body="Text")


def kinds(store: Store) -> list[str]:
    return [row["kind"] for row in store._db.execute("SELECT kind FROM events ORDER BY id")]


@pytest.fixture
def offered(store: Store, make_job) -> Store:
    store.add_job(make_job())
    store.set_status(1, "offered")
    return store


def test_an_email_application_leaves_its_steps(offered: Store) -> None:
    offered.save_draft(1, "jobs@example.com", LETTER, "hash")
    offered.link_draft_message(1, 7)
    assert offered.claim_draft(1, 7, "hash") == "claimed"
    offered.set_draft_status(1, "failed")
    assert offered.claim_draft(1, 7, "hash") == "claimed"
    offered.mark_applied(1, "sent")
    assert kinds(offered) == [
        "found", "offered", "drafted", "sending", "failed", "sending", "sent",
    ]  # fmt: skip


def test_a_failure_keeps_its_kind_but_no_text(offered: Store) -> None:
    offered.save_draft(1, "jobs@example.com", LETTER, "hash")
    offered.set_draft_status(1, "failed", "login")
    offered.set_draft_status(1, "unconfirmed")
    offered.mark_applied(1, "sent", "in_sent")
    details = [row["detail"] for row in offered._db.execute("SELECT detail FROM events")]
    assert details == [None, None, None, "login", None, "in_sent"]


def test_other_answers_are_recorded_too(offered: Store, make_job) -> None:
    offered.save_draft(1, None, LETTER, "hash")
    offered.link_draft_message(1, 7)
    assert offered.cancel_draft(1, 7)
    assert offered.skip_job(1)
    offered.add_job(make_job(title="Data Intern", url="https://example.com/2"))
    offered.set_status(2, "offered")
    offered.save_draft(2, None, LETTER, "hash")
    offered.mark_applied(2, "manual")
    assert kinds(offered) == [
        "found", "offered", "drafted", "cancelled", "skipped", "found", "offered", "drafted",
        "manual",
    ]  # fmt: skip


def test_what_did_not_happen_is_not_recorded(offered: Store) -> None:
    before = kinds(offered)
    assert not offered.cancel_draft(1, 7), "there is no draft"
    assert not offered.skip_job(99)
    assert not offered.save_draft(99, None, LETTER, "hash")
    assert kinds(offered) == before


def test_test_mode_is_recorded_as_a_test(offered: Store) -> None:
    offered.save_draft(1, "jobs@example.com", LETTER, "hash")
    offered.set_draft_status(1, "draft")
    assert kinds(offered)[-1] == "tested"


def test_the_same_listing_is_found_once(store: Store, make_job) -> None:
    store.add_job(make_job())
    store.add_job(make_job())
    assert kinds(store) == ["found"]


def test_a_phase_2_database_gets_no_invented_history(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.reserve_ai_call("assessment", "m", "2026-12-01T10:00:00", ("", ""), _limits())
    store.close()
    db = sqlite3.connect(path)
    db.executescript(WITHOUT_VERSION_5)
    db.executescript("DROP TABLE events; DROP TABLE searches; PRAGMA user_version = 2")
    before, rows = list(db.iterdump()), content(db)
    db.close()

    store = Store(path)
    assert kinds(store) == [], "a last-seen time says nothing about when it was found"
    assert store.get_meta(HISTORY_SINCE)
    assert store.ai_usage("").assessments == 1
    store.add_job(make_job(title="New Intern", url="https://example.com/new"))
    assert kinds(store) == ["found"]
    store.close()
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
    assert lost(rows, content(db)) == []
    db.close()
    backup = sqlite3.connect(tmp_path / "agent.db.v2.bak")
    assert list(backup.iterdump()) == before
    backup.close()


def test_a_phase_3_database_keeps_its_events(tmp_path: Path, make_job) -> None:
    path = tmp_path / "agent.db"
    store = Store(path)
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.save_draft(1, "jobs@example.com", LETTER, "hash")
    store.set_draft_status(1, "failed")
    store.close()
    db = sqlite3.connect(path)
    db.executescript(WITHOUT_VERSION_5)
    db.executescript("ALTER TABLE events DROP COLUMN detail; PRAGMA user_version = 3")
    before = list(db.iterdump())
    db.close()

    store = Store(path)
    assert kinds(store) == ["found", "offered", "drafted", "failed"]
    old = [row["detail"] for row in store._db.execute("SELECT detail FROM events")]
    assert old == [None] * 4, "the reason of an old failure is not known"
    store.set_draft_status(1, "failed", "connection")
    assert store._db.execute("SELECT detail FROM events ORDER BY id DESC").fetchone()[0]
    store.close()
    backup = sqlite3.connect(tmp_path / "agent.db.v3.bak")
    assert list(backup.iterdump()) == before
    backup.close()


def test_a_new_database_knows_its_whole_history(store: Store) -> None:
    assert store.get_meta(HISTORY_SINCE) is None


class Broken:
    name = "broken"

    def __init__(self, problem: Exception) -> None:
        self.problem = problem

    def fetch(self, wanted):
        raise self.problem


class Working:
    name = "working"

    def fetch(self, wanted):
        return []


@pytest.mark.parametrize(
    ("sources", "was_read"),
    [
        ([Working()], True),
        ([Broken(SourceError("down")), Working()], True),
        ([Broken(SourceError("down"))], False),
        ([Broken(PartialResult([], ["all boards"]))], False),
    ],
)
def test_a_search_that_read_nothing_is_not_a_success(sources, was_read, profile) -> None:
    result = SearchResult()
    collect(sources, profile, result)
    assert result.was_read is was_read


def test_one_working_company_page_is_enough(profile, make_job) -> None:
    result = SearchResult()
    jobs = collect([Broken(PartialResult([make_job()], ["one board"]))], profile, result)
    assert (len(jobs), result.was_read, result.failed_sources) == (1, True, ["one board"])


def _limits():
    from internship_agent.settings import CallLimits

    return CallLimits(5, 5)
