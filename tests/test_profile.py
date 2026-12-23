from pathlib import Path

import pytest
from dotenv import dotenv_values
from pydantic import ValidationError

from internship_agent.profile import Place, Profile, load_profile


def test_assistant_never_sees_private_details(profile: Profile) -> None:
    shared = profile.for_assistant()
    for private in ("alex@example.com", "+48", "52.2206", "21.011", "Example\n", "08:00"):
        assert private not in shared
    assert "Alex" in shared
    assert "Python" in shared


def test_the_university_is_as_private_as_home(profile: Profile) -> None:
    student = profile.model_copy(update={"campus": Place(lat=52.98765, lon=20.98765)})
    assert "98765" not in student.for_assistant()
    assert student.for_assistant() == profile.for_assistant(), "or every answer is paid for again"


def test_typo_in_the_file_is_reported(profile: Profile) -> None:
    with pytest.raises(ValidationError, match="skils"):
        Profile.model_validate({**profile.model_dump(), "skils": ["Python"]})


def test_language_level(profile: Profile) -> None:
    assert profile.language_level("EN") == 4
    assert profile.language_level("de") == 0


def test_example_files_match_the_code() -> None:
    root = Path(__file__).parents[1]
    assert load_profile(root / "profile.example.yaml").name == "Alex Example"
    settings = (root / "src/internship_agent/settings.py").read_text(encoding="utf-8")
    for name in dotenv_values(root / ".env.example"):
        assert f'"{name}"' in settings
