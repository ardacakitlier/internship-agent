"""One search from start to finish: what it may do, what it records, and never two at once."""

import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from internship_agent import discovery
from internship_agent.discovery import Discovery
from internship_agent.models import Reading, SearchProgress
from internship_agent.profile import Board
from internship_agent.sources import SourceError
from internship_agent.sources.career_boards import CareerBoards
from internship_agent.store import Store
from internship_agent.web import OnlyReading, reading_client
from test_pipeline import Source

OFFLINE = httpx.MockTransport(lambda _: httpx.Response(503))
SRC = Path(__file__).parents[1] / "src"


@pytest.fixture
def make_search(make_settings, profile, store):
    def build(*sources, store=store, **more: object) -> Discovery:
        client = httpx.Client(transport=OFFLINE)
        settings = make_settings()
        return Discovery(settings, profile, client, store, sources, "panel", **more)

    return build


def history(store: Store) -> list[dict]:
    return [dict(row) for row in store._db.execute("SELECT * FROM searches ORDER BY id")]


# --- What a search may do ---


def test_a_search_loads_nothing_that_can_act_for_the_student() -> None:
    """Applying, emails, messages and the paid AI are permissions of other modules."""
    code = (
        "import sys, internship_agent.discovery;"
        "bad = {'assistant', 'bot', 'drafts', 'gmail', 'google_account', 'telegram', 'app', "
        "'letters'};"
        "print(sorted(m for m in sys.modules if m.split('.')[0] in {'anthropic', 'smtplib'}"
        " or (m.startswith('internship_agent.') and m.split('.')[-1] in bad)))"
    )
    answer = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=SRC, check=True
    )
    assert answer.stdout.strip() == "[]"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_the_client_of_a_search_only_reads(method: str) -> None:
    with reading_client() as client, pytest.raises(OnlyReading, match=r"jobs\.example\.com"):
        client.request(method, "https://jobs.example.com/apply", content="name=Alex")


def test_a_search_changes_no_decision_of_the_student(make_search, store, make_job) -> None:
    jobs = [make_job(title=f"Intern {n}", url=f"https://x.example/{n}") for n in range(4)]
    make_search(Source(*jobs)).search()
    store.set_status(1, "offered")
    store.set_status(2, "skipped")
    store.mark_applied(3, "manual")
    before = [(job.id, job.status) for job in map(store.job, (1, 2, 3))]
    result = make_search(Source(*jobs)).search()
    assert [(job.id, job.status) for job in map(store.job, (1, 2, 3))] == before
    assert store.job(4).status == "new", "finding is not offering"
    assert (result.found, result.listings) == (0, 4)


# --- What it records ---


def test_the_history_tells_new_known_and_suitable_apart(make_search, store, make_job) -> None:
    good, other = make_job(), make_job(title="Data Intern", url="https://example.com/2")
    polish = make_job(
        title="Java Intern", url="https://example.com/3", description="Fluent Polish required"
    )
    make_search(Source(good)).search()
    result = make_search(Source(good, good, other, polish), Source(error=SourceError("x"))).search()
    assert (result.listings, result.found, result.suitable) == (3, 2, 2)
    first, second = history(store)
    assert (first["listings"], first["found"], first["suitable"]) == (1, 1, 1)
    assert (second["listings"], second["found"], second["suitable"]) == (3, 2, 2)
    assert (second["origin"], second["failed_sources"], second["offered"]) == ("panel", 1, 0)
    assert second["started_at"] <= second["finished_at"]
    assert store.search_progress().stage == "done"


def test_a_skipped_listing_is_not_counted_as_suitable(make_search, store, make_job) -> None:
    make_search(Source(make_job())).search()
    store.set_status(1, "skipped")
    assert make_search(Source(make_job())).search().suitable == 0


def test_a_search_without_any_answer_is_not_in_the_history(make_search, store) -> None:
    make_search(Source(error=SourceError("down"))).search()
    assert history(store) == []
    assert store.last_search_at() is None
    progress = store.search_progress()
    assert progress.stage == "offline"
    assert [reading.problem for reading in progress.readings] == ["unreachable"]


def test_progress_is_visible_from_outside(tmp_path, make_search, make_job) -> None:
    """Another program with the same database sees how far the search is."""
    path = tmp_path / "agent.db"
    seen: list[SearchProgress] = []

    class Watched(Source):
        def fetch(self, wanted):
            with closing(Store(path)) as other:
                seen.append(other.search_progress())
            return super().fetch(wanted)

    with closing(Store(path)) as store:
        sources = [Watched(make_job()), Watched(error=SourceError("x")), Watched()]
        make_search(*sources, store=store).search()
    assert [(one.stage, one.total, len(one.readings)) for one in seen] == [
        ("sources", 3, 0), ("sources", 3, 1), ("sources", 3, 2),
    ]  # fmt: skip
    assert seen[2].readings[0] == Reading(provider="fake", name="fake", listings=1)
    assert seen[2].readings[1].problem == "unreachable"


def test_every_company_is_a_source_of_its_own(make_search, store) -> None:
    client = httpx.Client(transport=OFFLINE)
    boards = [Board(provider="lever", token=name, company=name) for name in ("a", "b", "c")]
    make_search(CareerBoards(client, boards), Source()).search()
    progress = store.search_progress()
    assert (progress.total, len(progress.readings)) == (4, 4)
    assert history(store)[0]["failed_sources"] == 3


# --- Never two at once ---


def running(now: datetime, **changes: object) -> SearchProgress:
    values = {"token": "x", "origin": "daily", "started_at": now, "updated_at": now}
    return SearchProgress(**values | changes)


def test_a_second_search_does_not_start(make_search, store, make_job) -> None:
    now = datetime.now(UTC)
    assert store.claim_search(running(now), now)
    assert make_search(Source(make_job())).search() is None
    assert store.jobs("new") == [], "nothing was read"
    assert store.search_progress().token == "x"


@pytest.mark.parametrize("stage", ["done", "offline", "failed"])
def test_a_finished_search_is_not_in_the_way(store, stage: str) -> None:
    now = datetime.now(UTC)
    assert store.claim_search(running(now, stage=stage), now)
    assert store.claim_search(running(now, token="y"), now)


def test_a_search_that_was_cut_off_blocks_nobody_for_long(store) -> None:
    now = datetime.now(UTC)
    store.claim_search(running(now - timedelta(minutes=4)), now)
    assert not store.claim_search(running(now, token="y"), now)
    assert store.claim_search(running(now, token="y"), now + timedelta(minutes=1))
    store.save_progress(running(now, stage="done"))
    assert store.search_progress().token == "y", "the old search cannot write over the new one"


def test_two_programs_cannot_claim_the_same_search(tmp_path) -> None:
    now = datetime.now(UTC)
    with closing(Store(tmp_path / "a.db")) as one, closing(Store(tmp_path / "a.db")) as two:
        assert [one.claim_search(running(now), now), two.claim_search(running(now), now)] == [
            True, False,
        ]  # fmt: skip


def test_a_mistake_in_the_program_frees_the_way(make_search, store, monkeypatch) -> None:
    def fail(*_: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(discovery, "search", fail)
    with pytest.raises(RuntimeError):
        make_search(Source()).search()
    assert store.search_progress().stage == "failed"
    monkeypatch.undo()
    assert make_search(Source()).search() is not None


# --- Listings that are gone ---


def at_acme(make_job, number: int, **changes: object):
    values = {
        "source": "greenhouse",
        "title": f"Intern {number}",
        "provider_id": f"greenhouse:{number}",
        "url": f"https://x.example/{number}",
    }
    return make_job(**values | changes)


ACME = [("greenhouse", "Acme")]


def closed(store: Store) -> list[int]:
    rows = store._db.execute("SELECT id FROM jobs WHERE closed_at IS NOT NULL ORDER BY id")
    return [row["id"] for row in rows]


def test_what_a_company_no_longer_shows_is_closed_until_it_comes_back(store, make_job) -> None:
    one, two = at_acme(make_job, 1), at_acme(make_job, 2)
    store.add_search_results([one, two], ACME)
    store.mark_applied(1, "manual")
    store.add_search_results([two], ACME)
    assert closed(store) == [1]
    assert store.job(1).status == "applied", "the application is not touched"
    store.add_search_results([one, two], ACME)
    assert closed(store) == []


def test_a_company_that_could_not_be_read_closes_nothing(store, make_job) -> None:
    store.add_search_results([at_acme(make_job, 1), at_acme(make_job, 2, company="Other")], ACME)
    store.add_search_results([], [])
    store.add_search_results([], [("lever", "Acme")])
    assert closed(store) == []


def test_what_the_filter_leaves_out_is_not_closed(store, make_job) -> None:
    remote = at_acme(make_job, 1, location="Remote", is_remote=True)
    store.add_search_results([remote], ACME)
    store.add_search_results([], ACME, lambda job: not job.is_remote)
    assert closed(store) == [], "the student switched remote work off, the company closed nothing"


def test_a_search_engine_neither_closes_nor_opens(store, make_job) -> None:
    engine = make_job(source="adzuna", title="Intern 1", provider_id="adzuna:7")
    store.add_search_results([at_acme(make_job, 1), engine], ACME)
    assert len(store.jobs("new")) == 1
    store.add_search_results([], [*ACME, ("adzuna", "Adzuna")])
    assert closed(store) == [1]
    store.add_search_results([engine], [("adzuna", "Adzuna")])
    assert closed(store) == [1], "engines go on showing what a company has closed"


@pytest.mark.parametrize("copy_first", [True, False])
def test_a_copy_in_the_same_search_does_not_hide_that_the_company_closed_it(
    store, make_job, copy_first
) -> None:
    """The company's page was read to the end without it, and a search engine still shows it."""
    own = at_acme(make_job, 1)
    # Another site can write the name in its own way, and it may have been the first to be found.
    engine = make_job(
        source="adzuna", title="Intern 1", company="ACME", provider_id="adzuna:7", description="…"
    )
    store.add_search_results([engine if copy_first else own])
    store.add_search_results([own, engine], ACME)
    assert closed(store) == [] and len(store.jobs("new")) == 1
    store.add_search_results([engine], ACME)
    assert closed(store) == [1]


def test_a_listing_that_moved_to_another_page_of_the_company_stays_open(store, make_job) -> None:
    old = at_acme(make_job, 1, description="Send your CV to old@acme.example")
    new = make_job(
        source="lever", title="Intern 1", provider_id="lever:a", description="Apply here"
    )
    both = [*ACME, ("lever", "Acme")]
    store.add_search_results([old, new], both)
    store.set_status(1, "offered")
    assert store.job(1).job.description == old.description

    store.add_search_results([new], [("lever", "Acme")])
    assert store.job(1).job.description == old.description, "the old page could not be read"
    store.add_search_results([new], both)
    assert closed(store) == []
    assert store.job(1).job.description == "Apply here", "the text of the page that is left counts"
    assert store.was_edited_since(1, "offered")

    # Both are gone, and later one of them is back.
    store.add_search_results([], both)
    assert closed(store) == [1]
    store.add_search_results([old], ACME)
    assert closed(store) == []
    assert store.job(1).job.description == old.description


def test_an_expired_or_closed_listing_is_not_offered(make_search, store, make_job) -> None:
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date()
    late = at_acme(make_job, 1, description=f"Python and SQL. Apply by {yesterday.isoformat()}.")
    fresh = at_acme(make_job, 2)
    result = make_search(Source(late, fresh)).search()
    assert (result.listings, result.suitable) == (2, 1)
    assert [offer.job.title for offer in result.offers] == ["Intern 2"]
    assert store.job(1).status == "new", "it stays visible"


def test_the_last_day_follows_the_page_of_the_company(store, make_job) -> None:
    def last_day() -> str | None:
        return store._db.execute("SELECT closes_on FROM jobs").fetchone()[0]

    first = at_acme(make_job, 1, description="Apply by 2027-02-01.")
    store.add_job(first)
    assert last_day() == "2027-02-01"
    store.set_status(1, "offered")
    store.add_job(at_acme(make_job, 1, description="Apply by 2027-03-01."))
    assert last_day() == "2027-03-01", "longer time to apply counts for an offered listing too"
    store.add_job(make_job(source="adzuna", title="Intern 1", provider_id="adzuna:7"))
    assert last_day() == "2027-03-01"


# --- The free rules beside the AI ---


def test_the_button_does_not_replace_what_the_ai_said(
    make_settings, profile, store, make_job, make_assessment
) -> None:
    from test_pipeline import Reader, run

    run([Source(make_job())], store, profile, Reader(lambda _: make_assessment(skill_match=91)))
    read = store.job(1)
    assert not read.decision.by_rules

    def press(ai_mode: str, person) -> None:
        settings = make_settings(AI_MODE=ai_mode)
        client = httpx.Client(transport=OFFLINE)
        Discovery(settings, person, client, store, [Source(make_job())], "panel").search()

    press("economy", profile)
    assert store.job(1).assessment.skill_match == 91
    press("economy", profile.model_copy(update={"skills": ["Rust"]}))
    assert store.job(1).decision.by_rules, "for other skills, the old answer says nothing"
