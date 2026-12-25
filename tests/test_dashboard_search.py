"""The button that starts a search: when it works, what it shows, and what it can never do."""

import threading
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from internship_agent import discovery
from internship_agent.dashboard import search as panel
from internship_agent.dashboard.api import create_app
from internship_agent.dashboard.demo import demo_home
from internship_agent.dashboard.search import Searches
from internship_agent.discovery import Discovery
from internship_agent.models import Reading, SearchProgress
from internship_agent.profile import Board
from internship_agent.settings import Settings
from internship_agent.sources import SourceError
from internship_agent.store import Store
from internship_agent.web import OnlyReading
from test_pipeline import Source
from tests_support import NOW

OURS = {"x-internos": "1", "sec-fetch-site": "same-origin", "sec-fetch-mode": "cors"}


class Panel:
    """The dashboard of one student, whose sources are made up and whose clock is set by hand."""

    def __init__(self, settings: Settings, static: Path) -> None:
        self.settings = settings
        self.sources: list = []
        self.now = datetime.now(NOW.tzinfo)
        self.asked: list[httpx.Request] = []
        self.searches = Searches(settings, self._client)
        app = create_app(settings, static=static, now=lambda: self.now, searches=self.searches)
        self.browser = TestClient(app, base_url="http://127.0.0.1")

    def _client(self) -> httpx.Client:
        def respond(request: httpx.Request) -> httpx.Response:
            self.asked.append(request)
            return httpx.Response(503)

        return httpx.Client(transport=httpx.MockTransport(respond))

    def state(self) -> dict:
        return self.browser.get("/api/v1/search").json()

    def press(self) -> tuple[int, str]:
        answer = self.browser.post("/api/v1/search", headers=OURS)
        return answer.status_code, answer.json().get("error", {}).get("code", "")

    def search(self) -> dict:
        assert self.press() == (202, "")
        self.searches.wait()
        return self.state()


@pytest.fixture
def dashboard(home, make_settings, tmp_path_factory, monkeypatch) -> Panel:
    made = Panel(make_settings(), tmp_path_factory.mktemp("no-build"))
    monkeypatch.setattr(panel, "build_sources", lambda *_: made.sources)
    return made


def test_a_search_from_the_dashboard(dashboard: Panel, make_job) -> None:
    before = dashboard.state()
    assert (before["blocked"], before["progress"], before["history"]) == (None, None, [])
    assert before["sources"] == len(discovery.DEFAULT_BOARDS)
    assert not dashboard.settings.database.exists(), "looking creates nothing"

    known = make_job(title="Data Intern", url="https://example.com/2")
    dashboard.sources = [Source(make_job(), known), Source(error=SourceError("SECRET", "refused"))]
    after = dashboard.search()
    assert after["blocked"] == "pause"
    progress = after["progress"]
    assert (progress["stage"], progress["is_running"], progress["total"]) == ("done", False, 2)
    (search,) = after["history"]
    assert {name: search[name] for name in ("origin", "listings", "new", "known", "suitable")} == {
        "origin": "panel", "listings": 2, "new": 2, "known": 0, "suitable": 2,
    }  # fmt: skip
    assert [(one["listings"], one["problem"]) for one in search["readings"]] == [
        (2, None), (0, "refused"),
    ]  # fmt: skip
    assert "SECRET" not in str(after)
    jobs = dashboard.browser.get("/api/v1/jobs").json()
    assert (jobs["total"], {job["status"] for job in jobs["items"]}) == (2, {"new"})


def test_the_next_search_counts_what_it_knows(dashboard: Panel, make_job) -> None:
    dashboard.sources = [Source(make_job())]
    dashboard.search()
    dashboard.sources = [Source(make_job(), make_job(title="Other Intern", url="https://x.y/2"))]
    dashboard.now += timedelta(minutes=16)
    newest, oldest = dashboard.search()["history"]
    assert (newest["listings"], newest["new"], newest["known"]) == (2, 1, 1)
    assert oldest["new"] == 1


def test_a_pause_after_each_search(dashboard: Panel) -> None:
    dashboard.sources = [Source()]
    state = dashboard.search()
    assert dashboard.press() == (429, "search_too_soon")
    again = datetime.fromisoformat(state["next_at"])
    dashboard.now = again - timedelta(seconds=1)
    assert dashboard.press() == (429, "search_too_soon")
    dashboard.now = again
    assert dashboard.state()["blocked"] is None
    assert dashboard.press() == (202, "")
    dashboard.searches.wait()


def test_without_any_answer_one_can_try_again_at_once(dashboard: Panel) -> None:
    dashboard.sources = [Source(error=SourceError("down"))]
    state = dashboard.search()
    assert (state["blocked"], state["history"]) == (None, [])
    assert state["progress"]["stage"] == "offline"
    assert dashboard.press() == (202, "")
    dashboard.searches.wait()


def test_only_one_search_at_a_time(dashboard: Panel, profile, make_job) -> None:
    is_reading, may_go_on = threading.Event(), threading.Event()

    class Slow(Source):
        def fetch(self, wanted):
            is_reading.set()
            assert may_go_on.wait(10)
            return super().fetch(wanted)

    dashboard.sources = [Source(make_job()), Slow()]
    assert dashboard.press() == (202, "")
    first = dashboard.searches._thread
    try:
        assert is_reading.wait(10)
        dashboard.now = datetime.now(NOW.tzinfo)
        state = dashboard.state()
        assert (state["blocked"], state["progress"]["stage"]) == ("running", "sources")
        assert (state["progress"]["total"], len(state["progress"]["readings"])) == (2, 1)
        assert dashboard.press() == (409, "search_running")
        with httpx.Client() as client, closing(Store(dashboard.settings.database)) as store:
            daily = Discovery(dashboard.settings, profile, client, store, [], "daily")
            assert daily.search() is None, "also not in another program"
    finally:
        may_go_on.set()
        first.join()
    dashboard.now = datetime.now(NOW.tzinfo)
    assert dashboard.state()["progress"]["stage"] == "done"
    assert len(dashboard.state()["history"]) == 1


def test_a_search_that_was_cut_off_is_said_to_have_stopped(dashboard: Panel) -> None:
    store = Store(dashboard.settings.database)
    begun = dashboard.now - timedelta(minutes=9)
    lost = SearchProgress(
        token="x", origin="panel", started_at=begun, updated_at=begun, stage="sources", total=52
    )
    store.claim_search(lost, begun)
    store.close()
    state = dashboard.state()
    assert (state["blocked"], state["progress"]["stage"]) == (None, "failed")


def test_a_mistake_in_a_source_stops_nothing_else(dashboard: Panel, make_job) -> None:
    dashboard.sources = [Source(error=KeyError("title")), Source(make_job())]
    state = dashboard.search()
    assert state["history"][0]["new"] == 1
    assert state["history"][0]["failed_sources"] == 1


def test_an_unexpected_mistake_is_shown_and_not_told_in_detail(
    dashboard: Panel, monkeypatch, caplog
) -> None:
    def fail(*_: object) -> None:
        raise RuntimeError("SECRET")

    monkeypatch.setattr(discovery, "search", fail)
    state = dashboard.search()
    assert (state["blocked"], state["progress"]["stage"]) == (None, "failed")
    assert "RuntimeError" in caplog.text
    assert "SECRET" not in caplog.text + str(state)


def test_a_search_needs_a_profile(dashboard: Panel) -> None:
    (dashboard.settings.private / "profile.yaml").unlink()
    state = dashboard.state()
    assert (state["blocked"], state["sources"]) == ("profile", None)
    assert dashboard.press() == (404, "profile_missing")
    assert not dashboard.settings.database.exists()


def test_the_button_costs_nothing_in_any_mode(
    dashboard: Panel, make_settings, make_job, tmp_path_factory, monkeypatch
) -> None:
    """With an AI mode, a key, Telegram, Gmail and real emails switched on."""
    settings = make_settings(
        AI_MODE="quality", ANTHROPIC_API_KEY="k", SEND_EMAILS="true",
        TELEGRAM_BOT_TOKEN="t", TELEGRAM_CHAT_ID="1", GMAIL_ADDRESS="a@example.com",
        GMAIL_APP_PASSWORD="p",
    )  # fmt: skip
    ready = Panel(settings, tmp_path_factory.mktemp("no-build"))
    ready.sources = [Source(make_job())]
    monkeypatch.setattr(panel, "build_sources", lambda *_: ready.sources)
    ready.search()
    store = Store(settings.database)
    assert store.ai_usage("").requests == 0
    assert (store.job(1).status, store.job(1).decision.by_rules) == ("new", True)
    assert store.draft(1) is None
    store.close()
    assert {request.method for request in ready.asked} == {"GET"}
    assert {request.url.host for request in ready.asked} == {"mkuran.pl"}, "only the timetable"


def test_the_real_client_refuses_to_send(make_settings) -> None:
    with Searches(make_settings())._make_client() as client, pytest.raises(OnlyReading):
        client.post("https://jobs.example.com/apply")


def test_the_number_of_sources_is_the_one_that_is_read(make_settings, profile) -> None:
    profile.extra_boards.append(Board(provider="lever", token="x", company="X"))
    settings = make_settings(
        ADZUNA_APP_ID="i", ADZUNA_APP_KEY="k", READ_JOB_ALERTS="true",
        GMAIL_ADDRESS="a@example.com", GMAIL_APP_PASSWORD="p",
    )  # fmt: skip
    with httpx.Client() as client:
        sources = discovery.build_sources(client, settings, profile)
    assert discovery.expected_sources(settings, profile) == discovery._count(sources)


def test_a_search_from_before_version_8(dashboard: Panel) -> None:
    store = Store(dashboard.settings.database)
    store.add_search(7, 2, 1)
    store._db.execute("UPDATE searches SET origin = NULL")
    store._db.commit()
    store.close()
    (old,) = dashboard.state()["history"]
    assert (old["new"], old["failed_sources"]) == (7, 1)
    unknown = ("origin", "started_at", "listings", "known", "suitable", "readings")
    assert [old[name] for name in unknown] == [None] * 6


def test_the_demo_shows_searches_but_starts_none(monkeypatch) -> None:
    monkeypatch.setattr(Searches, "start", lambda *_: pytest.fail("it must not search"))
    with demo_home(NOW) as settings:
        app = create_app(settings, is_demo=True, now=lambda: NOW)
        browser = TestClient(app, base_url="http://127.0.0.1")
        state = browser.get("/api/v1/search").json()
        answer = browser.post("/api/v1/search", headers=OURS)
    assert (answer.status_code, answer.json()["error"]["code"]) == (403, "demo_only")
    assert state["blocked"] == "demo"
    assert len(state["history"]) == 20
    last = state["history"][0]
    assert last["listings"] == last["new"] + last["known"]
    assert 0 < last["suitable"] <= last["listings"]
    assert any(search["failed_sources"] for search in state["history"])
    names = {reading["name"] for reading in last["readings"]}
    assert not names & {board.company for board in discovery.DEFAULT_BOARDS}, "all made up"


# --- What a listing says about itself ---


def listing(ask, job_id: int) -> dict:
    return next(job for job in ask("jobs", page_size=100)["items"] if job["id"] == job_id)


def test_closed_and_expired_listings_are_marked_and_stand_last(add, agent, ask) -> None:
    best = add(95, description="Apply by 2026-12-20.")
    closed = add(90)
    unseen = add(85)
    ruled_out = add(80, keep=False, has_conflict=True)
    weak = add(40, keep=False)
    late = add(70, description="Apply by 2099-01-31.")
    with agent._db as db:
        db.execute("UPDATE jobs SET closes_on = '2020-01-01' WHERE id = ?", (best,))
        db.execute("UPDATE jobs SET closed_at = CURRENT_TIMESTAMP WHERE id = ?", (closed,))
        db.execute("UPDATE jobs SET seen_at = '2020-01-01 00:00:00' WHERE id = ?", (unseen,))
    items = ask("jobs")["items"]
    assert [job["id"] for job in items] == [late, weak, ruled_out, best, closed, unseen]
    assert [job["listing"] for job in items] == [
        "listed", "listed", "listed", "expired", "closed", "unseen",
    ]  # fmt: skip
    assert items[0]["closes_on"] == "2099-01-31"
    assert [job["id"] for job in ask("jobs", open_match="true")["items"]] == [late]


def test_listings_are_filtered_by_the_kind_of_work(add, ask) -> None:
    qa, _, support, other = (
        add(title=title)
        for title in ("QA Tester Intern", "Java Intern", "IT Support Intern", "Marketing Intern")
    )
    assert listing(ask, support)["position"] == "support"
    assert [job["id"] for job in ask("jobs", position="testing")["items"]] == [qa]
    options = ask("jobs/filters")["positions"]
    assert {one["value"]: one["count"] for one in options} == {
        "testing": 1, "software": 1, "support": 1, "other": 1,
    }  # fmt: skip
    assert options[-1]["value"] == "other"
    assert listing(ask, other)["position"] == "other"
    ask("jobs", expect=422, position="chef")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Open to students of every year of studies", "first_year"),
        ("Dla studentów dowolnego roku studiów", "first_year"),
        ("You are a student in the 1st, 2nd or 3rd year of studies", "first_year"),
        ("No prior experience is required", "no_experience"),
        ("Doświadczenie zawodowe nie jest wymagane", "no_experience"),
        ("You are a student in the 3rd year of studies", None),
        ("Python and SQL", None),
        ("Experience with Python is required", None),
    ],
)
def test_a_listing_that_welcomes_beginners(add, ask, text: str, expected: str | None) -> None:
    job = add(80, description=text)
    assert listing(ask, job)["beginners"] == expected


def test_reading_is_what_the_database_keeps(store) -> None:
    kept = [Reading(provider="lever", name="Acme", listings=2, problem="partial")]
    store.add_search(1, 0, 1, readings=kept)
    row = store._db.execute("SELECT readings FROM searches").fetchone()
    assert "partial" in row["readings"]
