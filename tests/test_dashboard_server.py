"""Who may ask the dashboard, what files it serves, and the demo that touches nothing real."""

import json
import os
import re
import socket
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from internship_agent import cli
from internship_agent.dashboard import server
from internship_agent.dashboard.api import create_app
from internship_agent.dashboard.demo import demo_home
from internship_agent.dashboard.demo_data import LISTINGS
from internship_agent.store import Store
from tests_support import WITHOUT_VERSION_5

SRC = Path(__file__).parents[1] / "src"


@pytest.fixture
def static(tmp_path: Path) -> Path:
    folder = tmp_path / "secret-parent" / "static"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>InternOS</title>", encoding="utf-8")
    (folder / "assets" / "app-1a2b.js").write_text("run()", encoding="utf-8")
    (folder.parent / "private.txt").write_text("PRIVATE", encoding="utf-8")
    return folder


@pytest.fixture
def client(static: Path, make_settings) -> TestClient:
    return TestClient(create_app(make_settings(), static=static), base_url="http://127.0.0.1")


# --- Who may ask ---


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "192.168.1.5"])
def test_other_host_names_are_refused(client: TestClient, host: str) -> None:
    for path in ("/", "/api/v1/profile"):
        assert client.get(path, headers={"host": host}).status_code == 400


def test_localhost_is_allowed(client: TestClient) -> None:
    assert client.get("/api/v1/health", headers={"host": "localhost:8765"}).status_code == 200


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_other_websites_cannot_ask(client: TestClient, site: str) -> None:
    headers = {"sec-fetch-site": site, "sec-fetch-mode": "cors", "origin": "http://localhost:3000"}
    answer = client.get("/api/v1/overview", headers=headers)
    assert (answer.status_code, answer.json()["error"]["code"]) == (403, "other_site")


def test_the_dashboard_itself_can_ask(client: TestClient) -> None:
    for headers in ({"sec-fetch-site": "same-origin"}, {"sec-fetch-site": "none"}, {}):
        assert client.get("/api/v1/health", headers=headers).status_code == 200
    link = {"sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate"}
    assert client.get("/", headers=link).status_code == 200


def test_every_answer_has_the_security_headers(client: TestClient) -> None:
    for path in ("/", "/assets/app-1a2b.js", "/api/v1/health", "/api/v1/nothing"):
        headers = client.get(path, headers={"origin": "https://evil.example"}).headers
        policy = headers["content-security-policy"]
        assert "default-src 'none'" in policy and "script-src 'self'" in policy
        assert "frame-ancestors 'none'" in policy
        assert "unsafe-inline" not in policy.split("script-src")[1].split(";")[0]
        assert headers["x-content-type-options"] == "nosniff"
        assert not [name for name in headers if name.startswith("access-control-")]
    assert client.get("/api/v1/health").headers["cache-control"] == "no-store"


def test_the_api_can_only_be_read_apart_from_starting_a_search(client: TestClient) -> None:
    for path in ("/api/v1/jobs", "/api/v1/settings", "/api/v1/applications"):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert client.request(method, path, headers={"x-internos": "1"}).status_code == 405
    paths = client.get("/api/v1/openapi.json").json()["paths"]
    assert len(paths) > 10
    others = [
        (path, method) for path, methods in paths.items() for method in methods if method != "get"
    ]
    assert others == [("/api/v1/search", "post")]


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"content-type": "application/x-www-form-urlencoded"},
        {"sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate"},
        {"sec-fetch-site": "cross-site", "sec-fetch-mode": "cors", "x-internos": "1"},
        {"sec-fetch-site": "same-site", "sec-fetch-mode": "cors", "x-internos": "1"},
        {"sec-fetch-site": "none", "sec-fetch-mode": "navigate", "x-internos": "1"},
        {"sec-fetch-site": "same-origin", "sec-fetch-mode": "cors"},
    ],
)
def test_no_other_website_can_start_a_search(client: TestClient, headers) -> None:
    answer = client.post("/api/v1/search", headers=headers)
    assert (answer.status_code, answer.json()["error"]["code"]) == (403, "other_site")


def test_a_browser_that_asks_first_is_not_encouraged(client: TestClient) -> None:
    """Before it sends a header of its own to another site, a browser asks with OPTIONS."""
    asks = {
        "origin": "https://evil.example",
        "access-control-request-method": "POST",
        "access-control-request-headers": "x-internos",
    }
    answer = client.options("/api/v1/search", headers=asks)
    assert answer.status_code in {403, 405}
    assert not [name for name in answer.headers if name.startswith("access-control-")]


def test_the_api_describes_itself(client: TestClient) -> None:
    schema = client.get("/api/v1/openapi.json").json()
    assert schema["info"]["title"] == "InternOS API"
    assert {"/api/v1/jobs", "/api/v1/jobs/{job_id}", "/api/v1/usage"} <= set(schema["paths"])
    file = schema["paths"].pop("/api/v1/calendar/interviews.ics")["get"]["responses"]["200"]
    assert set(file["content"]) == {"text/calendar"}
    for path, methods in schema["paths"].items():
        answer = methods["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        assert answer.get("$ref"), f"{path} has no typed answer"


# --- Files ---


def test_pages_are_served_by_the_frontend(client: TestClient) -> None:
    for path in ("/", "/discover", "/applications"):
        answer = client.get(path)
        assert "<title>InternOS</title>" in answer.text
        assert answer.headers["cache-control"] == "no-cache"
    script = client.get("/assets/app-1a2b.js")
    assert script.headers["content-type"].startswith("text/javascript")
    assert "immutable" in script.headers["cache-control"]
    assert client.get("/missing.js").status_code == 404
    assert client.get("/api/v2/jobs").json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "path",
    [
        "/../private.txt", "/%2e%2e/private.txt", "/..%2fprivate.txt", "/..%5cprivate.txt",
        "/assets/../../private.txt", "/assets/%2e%2e/%2e%2e/private.txt", "/%2e%2e%2fprivate.txt",
    ],
)  # fmt: skip
def test_no_other_file_can_be_read(client: TestClient, path: str) -> None:
    assert "PRIVATE" not in client.get(path).text


def test_missing_pages_are_explained(tmp_path: Path, make_settings) -> None:
    app = create_app(make_settings(), static=tmp_path / "nothing")
    client = TestClient(app, base_url="http://127.0.0.1")
    answer = client.get("/")
    assert answer.status_code == 503 and "npm --prefix frontend run build" in answer.text
    assert client.get("/api/v1/health").status_code == 200


# --- Demo ---


def test_the_demo_uses_the_agents_own_decisions() -> None:
    now = datetime(2026, 12, 23, 11, 0, tzinfo=UTC)
    outcomes = {listing.title: listing.outcome for listing in LISTINGS}
    assert 30 <= len(LISTINGS) == len(outcomes) <= 50
    with demo_home(now) as settings:
        store = Store(settings.database)
        for status in ("new", "rejected", "offered", "skipped", "applied"):
            for stored in store.jobs(status):  # type: ignore[arg-type]
                decision = stored.decision
                assert decision is not None
                expected = outcomes[stored.job.title]
                assert (status == "rejected") == (expected == "rejected")
                if status == "rejected":
                    assert not decision.keep, stored.job.title
                elif status != "new":
                    assert decision.keep, f"{stored.job.title} would not have been offered"
                else:
                    assert decision.keep or decision.by_rules, stored.job.title
        store.close()


@pytest.mark.parametrize("hour", [0, 3, 8, 23])
def test_the_demo_has_no_event_in_the_future(hour: int) -> None:
    now = datetime(2026, 12, 23, hour, 31, tzinfo=UTC)
    with demo_home(now) as settings:
        store = Store(settings.database)
        newest = [
            store._db.execute(f"SELECT MAX({column}) FROM {table}").fetchone()[0]
            for table, column in (
                ("events", "at"), ("searches", "finished_at"), ("drafts", "updated_at"),
                ("ai_calls", "started_at"), ("cvs", "saved_at"),
            )
        ]  # fmt: skip
        store.close()
    assert all(datetime.fromisoformat(at).replace(tzinfo=UTC) <= now for at in newest)


def test_the_demo_shows_every_state() -> None:
    """Regression: this used the real time, and right after midnight today has no search yet."""
    now = datetime.now(UTC).replace(hour=11) - timedelta(days=1)
    with demo_home(now) as settings:
        app = create_app(settings, is_demo=True, now=lambda: now)
        client = TestClient(app, base_url="http://127.0.0.1")
        overview = client.get("/api/v1/overview").json()
        # Creating a draft takes seconds, and the other one is only in older databases.
        assert {name for name, count in overview["applications"].items() if not count} == {
            "creating", "unconfirmed"
        }  # fmt: skip
        assert overview["attention"].pop("unconfirmed") == 0, "only in older databases"
        assert all(overview["attention"].values()), overview["attention"]
        assert overview["ai"]["assessments_today"]["used"] > 0
        assert client.get("/api/v1/health").json()["is_demo"] is True
        assert client.get("/api/v1/profile").json()["name"] == "Mira Halden"
        skills = client.get("/api/v1/skills").json()
        assert skills["nothing_missing"] and len(skills["learn"]) == 5
        assert any(skill["optional_in"] and skill["required_in"] for skill in skills["wanted"])
        cv = client.get("/api/v1/cv").json()
        assert cv["file"]["is_up_to_date"] and len(cv["versions"]) == 6
        assert {version["kind"] for version in cv["versions"]} == {"studio", "own"}
        states = {check["name"]: check["state"] for check in cv["file"]["checks"]}
        assert states.pop("extra_skills") == "warning"
        assert set(states.values()) == {"good"}
        listing = client.get("/api/v1/cv?listing=1").json()
        assert len({one["kind"] for one in listing["advice"]}) >= 2
        folder = settings.home
    assert not folder.exists()


@pytest.mark.parametrize("day", range(21, 28))
def test_the_demo_has_the_same_interviews_on_every_day_of_the_week(day: int) -> None:
    now = datetime(2026, 12, day, 23, 20, tzinfo=UTC)
    with demo_home(now) as settings:
        app = create_app(settings, is_demo=True, now=lambda: now)
        week = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/calendar").json()
    first, second = week["interviews"]
    assert first["clashes"] and not second["clashes"]
    assert second["link"] and not first["link"]
    assert len(week["without_time"]) == 1


def test_the_demo_never_opens_real_data(tmp_path: Path, monkeypatch) -> None:
    """With real files in the usual place, a real key, and no way to reach the network."""
    private = tmp_path / "private"
    private.mkdir()
    (tmp_path / ".env").write_text("AI_MODE=broken\nTELEGRAM_BOT_TOKEN=REAL", encoding="utf-8")
    (private / "profile.yaml").write_text("name: REAL PERSON", encoding="utf-8")
    (private / "agent.db").write_bytes(b"REAL DATABASE")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(tmp_path))
    monkeypatch.setenv("GMAIL_ADDRESS", "REAL@example.com")
    monkeypatch.setattr(server, "_serve", lambda app, *_: served.append(app_answers(app)))
    served: list[str] = []

    def app_answers(app) -> str:
        connect = socket.socket.connect

        def only_here(sock: socket.socket, address) -> None:  # asyncio on Windows talks to itself
            assert address[0] == "127.0.0.1", "the demo must not use the network"
            connect(sock, address)

        monkeypatch.setattr(socket.socket, "connect", only_here)
        client = TestClient(app, base_url="http://127.0.0.1")
        paths = (
            "overview", "jobs", "applications", "calendar", "calendar/interviews.ics", "usage",
            "profile", "settings", "health",
        )  # fmt: skip
        answers = [client.get(f"/api/v1/{path}") for path in paths]
        monkeypatch.undo()
        assert all(answer.status_code == 200 for answer in answers)
        return "".join(answer.text for answer in answers)

    monkeypatch.setattr(sys, "argv", ["x", "dashboard", "--demo", "--no-browser", "--port", "0"])
    monkeypatch.setattr(cli, "load_settings", lambda: pytest.fail("read the real settings"))
    with pytest.raises(SystemExit):
        cli.main()  # Port 0 is for tests only, not for people.
    server.run_dashboard(lambda: pytest.fail("read the real settings"), True, 0, False)
    assert len(served) == 1 and "REAL" not in served[0]
    assert (private / "agent.db").read_bytes() == b"REAL DATABASE"


# --- Starting ---


def test_a_used_port_is_explained(monkeypatch, capsys) -> None:
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        monkeypatch.setattr(
            sys, "argv", ["x", "dashboard", "--demo", "--no-browser", "--port", str(port)]
        )
        with pytest.raises(SystemExit) as stopped:
            cli.main()
    assert f"--port {port + 1}" in str(stopped.value)


def test_only_a_container_listens_on_every_address(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(server, "_CONTAINER_MARKS", (tmp_path / "mark",))
    with pytest.raises(server.CannotListen, match="not a container"):
        server._listen(0, in_container=True)
    (tmp_path / "mark").touch()
    for in_container, address in ((True, "0.0.0.0"), (False, "127.0.0.1")):
        with server._listen(0, in_container) as listener:
            assert listener.getsockname()[0] == address


def test_an_older_database_is_updated_before_the_first_visit(
    tmp_path: Path, make_settings, monkeypatch, make_job
) -> None:
    settings = make_settings()
    settings.private.mkdir()
    store = Store(settings.database)
    store.add_job(make_job())
    store._db.executescript(WITHOUT_VERSION_5)
    store._db.executescript("DROP TABLE events; DROP TABLE searches; PRAGMA user_version = 2")
    store.close()
    totals: list[int] = []

    def visit(app, *_: object) -> None:
        client = TestClient(app, base_url="http://127.0.0.1")
        totals.append(client.get("/api/v1/jobs").json()["total"])

    monkeypatch.setattr(server, "_serve", visit)
    server.run_dashboard(lambda: settings, False, 0, False)
    assert totals == [1]
    assert (settings.private / "agent.db.v2.bak").exists()


def test_the_real_server_listens_on_this_computer_only(tmp_path: Path) -> None:
    code = (
        "import sys; from internship_agent.dashboard.server import run_dashboard;"
        "run_dashboard(sys.exit, True, 0, False)"
    )
    env = os.environ | {"PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8"}
    process = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, encoding="utf-8",
        env=env, cwd=tmp_path,
    )  # fmt: skip
    try:
        assert process.stdout is not None
        address = next(
            match[0]
            for line in process.stdout
            if (match := re.search(r"http://127\.0\.0\.1:\d+", line))
        )
        with urllib.request.urlopen(f"{address}/api/v1/health", timeout=10) as answer:
            assert b'"is_demo":true' in answer.read()
        port = int(address.rsplit(":", 1)[1])
        own_address = socket.gethostbyname(socket.gethostname())
        if not own_address.startswith("127."):
            with pytest.raises(OSError):
                socket.create_connection((own_address, port), timeout=1).close()
    finally:
        process.terminate()
        process.wait(10)


def test_the_dashboard_does_not_even_load_the_ai_library(tmp_path: Path) -> None:
    code = """
import sys
from fastapi.testclient import TestClient
from internship_agent.dashboard.api import create_app
from internship_agent.dashboard.demo import demo_home
with demo_home() as settings:
    client = TestClient(create_app(settings), base_url="http://127.0.0.1")
    for path in ("overview", "jobs", "jobs/1", "applications", "usage", "profile", "settings",
                 "cv", "cv?listing=1"):
        assert client.get("/api/v1/" + path).status_code == 200
loaded = {"anthropic", "imaplib", "internship_agent.assistant", "internship_agent.gmail",
          "internship_agent.drafts", "internship_agent.google_account", "internship_agent.bot",
          "internship_agent.app"} & set(sys.modules)
print(sorted(loaded))
"""
    env = os.environ | {"PYTHONPATH": str(SRC)}
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=tmp_path
    )
    assert result.stdout.strip() == "[]", result.stderr


def test_the_frontend_knows_the_current_api() -> None:
    """If this fails: python -m internship_agent.dashboard.contract, then npm run api:types."""
    from internship_agent.dashboard.contract import CONTRACT, contract

    written = json.loads((SRC.parent / CONTRACT).read_text(encoding="utf-8"))
    assert written == json.loads(contract())
