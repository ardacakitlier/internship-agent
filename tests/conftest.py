from collections.abc import Callable
from pathlib import Path

import pytest

from internship_agent.cv_files import CvFiles
from internship_agent.models import Assessment, Job
from internship_agent.profile import Profile
from internship_agent.settings import Settings, load_settings
from internship_agent.store import Store

_AI_SETTINGS = (
    "AI_MODE", "USE_CLAUDE", "AI_ASSESSMENTS_PER_DAY", "AI_ASSESSMENTS_PER_MONTH",
    "AI_LETTERS_PER_DAY", "AI_LETTERS_PER_MONTH", "AI_BUDGET_TIMEZONE", "AI_PRICES",
    "ASSESS_MODEL", "LETTER_MODEL", "ASSESS_MAX_TOKENS", "LETTER_MAX_TOKENS",
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "READ_REPLIES", "CALENDAR_ICS_URL",
)  # fmt: skip


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch, tmp_path_factory) -> None:
    """The developer's own keys, sign-in and settings never reach a test."""
    for name in _AI_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    # Nothing listens here, so a request that is not mocked fails and costs nothing.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path_factory.mktemp("no-sign-in")))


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
def cv(tmp_path: Path) -> Path:
    path = tmp_path / "cv.pdf"
    path.write_bytes(b"%PDF-1.4")
    return path


@pytest.fixture
def cvs(store: Store, cv: Path, tmp_path: Path) -> CvFiles:
    """The versions of that CV, and those that the program makes."""
    return CvFiles(store, cv, tmp_path / "cv")
