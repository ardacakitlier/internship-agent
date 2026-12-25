from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from internship_agent import windows_task
from internship_agent.cv import CvDetails
from internship_agent.cv_files import CvFiles, plan_cv
from internship_agent.cv_pdf import write_cv
from internship_agent.dashboard.api import create_app
from internship_agent.models import Assessment, Decision, Job
from internship_agent.profile import Profile
from internship_agent.settings import Settings, load_settings
from internship_agent.store import Store
from tests_support import ASSESSMENT_FIELDS, NOW

_MADE_AT = datetime(2026, 9, 1, tzinfo=UTC)
_AI_SETTINGS = (
    "AI_MODE", "USE_CLAUDE", "AI_ASSESSMENTS_PER_DAY", "AI_ASSESSMENTS_PER_MONTH",
    "AI_LETTERS_PER_DAY", "AI_LETTERS_PER_MONTH", "AI_BUDGET_TIMEZONE", "AI_PRICES",
    "ASSESS_MODEL", "LETTER_MODEL", "ASSESS_MAX_TOKENS", "LETTER_MAX_TOKENS",
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "READ_REPLIES", "CALENDAR_ICS_URL",
    "SEND_EMAILS", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD",
)  # fmt: skip


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch, tmp_path_factory) -> None:
    """The developer's own keys, sign-in and settings never reach a test."""
    for name in _AI_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    # Nothing listens here, so a request that is not mocked fails and costs nothing.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path_factory.mktemp("no-sign-in")))


@pytest.fixture(autouse=True)
def no_real_browser(monkeypatch) -> None:
    """A test that wants a page opened says what opens it."""

    def refuse(address: str) -> None:
        pytest.fail(f"a test opened a page in the real browser: {address[:60]}")

    monkeypatch.setattr("webbrowser.open", refuse)


@pytest.fixture(autouse=True)
def no_real_task(monkeypatch) -> None:
    """No test may change what this computer starts by itself."""

    def refuse(*arguments: str) -> None:
        raise AssertionError(f"a test asked Windows: {arguments}")

    monkeypatch.setattr(windows_task, "_schtasks", refuse)


@pytest.fixture
def make_settings(tmp_path: Path, monkeypatch) -> Callable[..., Settings]:
    """Settings as they would be read from .env: make_settings(AI_MODE="economy")."""

    def build(**env: object) -> Settings:
        for name, value in env.items():
            monkeypatch.setenv(name, str(value))
        return load_settings(tmp_path)

    return build


@pytest.fixture
def profile() -> Profile:
    return Profile.model_validate(
        {
            "name": "Alex Example",
            "email": "alex@example.com",
            "phone": "+48 000 000 000",
            "education": {"university": "Example University", "degree": "CS", "year": 2},
            "skills": ["Python", "SQL"],
            "interests": ["backend"],
            "languages": {"en": "B2", "pl": "A2"},
            "home": {"lat": 52.2206, "lon": 21.0110},
            "max_commute_minutes": 45,
            "weekly_busy": {"mon": ["08:00-14:00 classes"], "tue": ["08:00-18:00 classes"]},
            "message_language": "en",
        }
    )


@pytest.fixture
def make_job() -> Callable[..., Job]:
    def build(**changes: object) -> Job:
        values = {
            "source": "test",
            "title": "Python Intern",
            "company": "Acme",
            "location": "Warszawa",
            "url": "https://example.com/1",
            "description": "Python and SQL. Apply: jobs@example.com",
        }
        return Job.model_validate(values | changes)

    return build


@pytest.fixture
def make_assessment() -> Callable[..., Assessment]:
    def build(**changes: object) -> Assessment:
        values = {
            "is_internship": True,
            "skill_match": 80,
            "listing_language": "en",
            "required_languages": [],
            "weekly_hours": None,
            "runs_during_term": None,
            "office_address": None,
            "reasons_for": [],
            "reasons_against": [],
        }
        return Assessment.model_validate(values | changes)

    return build


@pytest.fixture
def store() -> Store:
    return Store(":memory:")


@pytest.fixture
def cv_pdf(profile: Profile) -> Callable[..., bytes]:
    """A real CV of the student, or of somebody else: cv_pdf(email="old@example.com")."""

    def build(**changes: object) -> bytes:
        student = profile.model_copy(update=changes)
        return write_cv(plan_cv(student, CvDetails(), None).document, _MADE_AT).content

    return build


@pytest.fixture
def cv(tmp_path: Path, cv_pdf) -> Path:
    path = tmp_path / "cv.pdf"
    path.write_bytes(cv_pdf())
    return path


@pytest.fixture
def cvs(store: Store, cv: Path, tmp_path: Path) -> CvFiles:
    """The versions of that CV, and those that the program makes."""
    return CvFiles(store, cv, tmp_path / "cv")


# --- The dashboard ---


@pytest.fixture
def home(tmp_path: Path, profile) -> Path:
    private = tmp_path / "private"
    private.mkdir()
    (private / "profile.yaml").write_text(
        yaml.safe_dump(profile.model_dump(mode="json") | {"weekly_busy": {"mon": ["08:00-14:00"]}}),
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def agent(home: Path):
    """What the Telegram bot writes with."""
    store = Store(home / "private" / "agent.db")
    yield store
    store.close()


@pytest.fixture
def ask(home: Path, make_settings, tmp_path_factory):
    """ask('jobs', sort='score') returns the JSON; settings can be given with ask.env."""

    def get(path: str, expect: int = 200, **params):
        settings = make_settings(**get.env)
        app = create_app(settings, static=tmp_path_factory.mktemp("no-build"), now=lambda: NOW)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            response = client.get(f"/api/v1/{path}", params=params or None)
        assert response.status_code == expect, response.text
        return response.json()

    get.env = {}
    return get


@pytest.fixture
def add(agent: Store, make_job, make_assessment):
    """Stores one listing with a decision, and returns its id."""
    count = 0

    def build(score: int | None = 80, status: str = "new", keep: bool = True, **changes) -> int:
        nonlocal count
        count += 1
        facts = {k: changes.pop(k) for k in list(changes) if k in ASSESSMENT_FIELDS}
        rules = {k: changes.pop(k) for k in list(changes) if k in Decision.model_fields}
        values = {"title": f"Intern {count}", "url": f"https://example.com/{count}"} | changes
        assert agent.add_job(make_job(**values))
        if score is not None:
            decision = Decision(keep=keep, score=score, **rules)
            agent.save_evaluation(count, make_assessment(**facts), decision)
        if status != "new":
            agent.set_status(count, status)
        return count

    return build
