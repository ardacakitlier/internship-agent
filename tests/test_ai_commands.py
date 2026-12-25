"""`preview`, `usage` and a restarted `start`: every way in shares the same limits."""

import sys

import httpx
import pytest
import yaml

from internship_agent import app as app_module
from internship_agent import cli
from internship_agent.app import App, build_drafts
from internship_agent.demo import ConsoleChat
from internship_agent.store import Store
from internship_agent.telegram import Event
from test_pipeline import Source
from tests_support import FakeClaude


@pytest.fixture
def fake(monkeypatch) -> FakeClaude:
    fake = FakeClaude()
    monkeypatch.setattr("internship_agent.app.anthropic.Anthropic", fake.client)
    return fake


@pytest.fixture
def home(tmp_path, monkeypatch, profile, make_job, cv):
    """A set-up installation with fourteen listings on offer and no network."""
    private = tmp_path / "private"
    private.mkdir()
    data = profile.model_dump(mode="json", exclude={"weekly_busy", "work_start", "work_end"})
    (private / "profile.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    jobs = [make_job(title=f"Python Intern {n}", url=f"https://x.example/{n}") for n in range(14)]
    monkeypatch.setattr(app_module, "build_sources", lambda *_: [Source(*jobs)])
    offline = httpx.MockTransport(lambda _: httpx.Response(503))
    monkeypatch.setattr(cli, "http_client", lambda: httpx.Client(transport=offline))
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def command(home, monkeypatch, capsys):
    def run(name: str, **env: object) -> str:
        for key, value in env.items():
            monkeypatch.setenv(key, str(value))
        monkeypatch.setattr(sys, "argv", ["internship-agent", name])
        cli.main()
        return capsys.readouterr().out

    return run


def test_previews_cannot_get_around_the_limit(command, fake) -> None:
    first = command("preview", AI_MODE="economy")
    assert len(fake.requests) == 10
    assert "Fallback mode: the AI could not read 4 listings" in first
    assert "today 10/10 (0 left)" in first
    second = command("preview")
    assert len(fake.requests) == 10, "known answers are reused, and there is no budget for others"
    assert "From the cache, no request: 10" in second


def test_start_uses_what_a_preview_paid_for(
    command, fake, home, make_settings, profile, cv
) -> None:
    command("preview", AI_MODE="economy", AI_ASSESSMENTS_PER_DAY=14)
    assert len(fake.requests) == 14
    settings = make_settings()
    store = Store(settings.database)
    app = App(
        settings, profile, cli.http_client(), store, ConsoleChat(), cv, build_drafts(settings)
    )
    app.search_and_offer()
    assert len(fake.requests) == 14
    assert len(store.jobs("offered")) == profile.max_offers_per_day
    app.close()
    store.close()


def test_repeated_searches_and_restarts_share_the_budget(
    home, fake, make_settings, profile, cv, capsys
) -> None:
    settings = make_settings(AI_MODE="economy", AI_ASSESSMENTS_PER_DAY=5)
    for _ in range(2):  # the program is started twice, and /search is used twice each time
        store = Store(settings.database)
        app = App(
            settings, profile, cli.http_client(), store, ConsoleChat(), cv, build_drafts(settings)
        )
        for _ in range(2):
            app.bot.handle(Event(message_id=1, text="/search"))
        app.close()
        store.close()
    assert len(fake.requests) == 5
    store = Store(settings.database)
    assert store.jobs("rejected") == [], "nothing is dropped for lack of budget"
    assert len(store.jobs("offered")) == 14
    store.close()


def test_free_mode_makes_no_requests_at_all(
    home, command, fake, make_settings, profile, cv, capsys
) -> None:
    command("preview", ANTHROPIC_API_KEY="key", USE_CLAUDE="false")
    settings = make_settings()
    store = Store(settings.database)
    app = App(
        settings, profile, cli.http_client(), store, ConsoleChat(), cv, build_drafts(settings)
    )
    app.search_and_offer()
    first = store.jobs("offered")[0].id
    app.bot.handle(Event(message_id=0, action=f"apply:{first}"))
    draft = store.draft(first)
    app.bot.handle(Event(message_id=0, text="shorter", reply_to=draft.message_id))
    app.bot.handle(Event(message_id=0, text="/usage"))
    app.close()
    assert fake.requests == []
    assert "Python Intern" in draft.letter.subject
    shown = capsys.readouterr().out
    assert "was NOT changed" in shown
    assert "AI mode: free" in shown
    db = store._db.execute("SELECT COUNT(*) FROM ai_calls").fetchone()
    assert db[0] == 0
    store.close()


def test_a_whole_search_without_credentials(home, command, monkeypatch) -> None:
    monkeypatch.setattr("anthropic._client.default_credentials", lambda **_: None)
    shown = command("preview", AI_MODE="quality")
    assert "no Claude sign-in or API key was found" in shown
    assert "Python Intern 0" in shown
    assert "Fallback mode: ON" in shown
    assert "today 0/30" in shown


def test_usage_command(command, fake) -> None:
    command("preview", AI_MODE="economy", AI_PRICES="claude-haiku-5-5:1/5")
    shown = command("usage", ANTHROPIC_API_KEY="sk-ant-secret")
    assert "Listings read: today 10/10 (0 left), this month 10/200 (190 left)" in shown
    assert "Tokens: 10 000 in, 2 000 out" in shown
    assert "Estimated cost: $0.0200" in shown
    assert "estimate, not a bill" in shown
    assert "sk-ant" not in shown
    assert "alex@example.com" not in shown
    assert len(fake.requests) == 10


def test_usage_command_creates_nothing(command, home) -> None:
    before = sorted(home.rglob("*"))
    shown = command("usage", AI_MODE="economy")
    assert "Listings read: today 0/10 (10 left)" in shown
    assert sorted(home.rglob("*")) == before


def test_a_wrong_setting_stops_the_program_with_an_explanation(command) -> None:
    with pytest.raises(SystemExit, match="AI_MODE=cheap: use free, economy or quality"):
        command("preview", AI_MODE="cheap")
