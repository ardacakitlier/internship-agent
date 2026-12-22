from collections.abc import Callable
from pathlib import Path

import pytest

from internship_agent.models import Assessment, Job
from internship_agent.profile import Profile
from internship_agent.store import Store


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
