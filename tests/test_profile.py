from pathlib import Path

import pytest
import yaml
from dotenv import dotenv_values
from pydantic import ValidationError

from internship_agent.profile import Place, Profile, load_profile, without_values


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


def test_the_level_of_a_skill_is_the_students_own_word(profile: Profile) -> None:
    data = profile.model_dump()
    rated = Profile.model_validate({**data, "skill_levels": {"python ": "beginner"}})
    assert rated.skill_levels == {"Python": "beginner"}, "spelled as in the skills"
    assert "Python: beginner" in rated.for_assistant()
    assert rated.judging_key() != profile.judging_key(), "listings are judged again"
    with pytest.raises(ValidationError, match="stand in 'skills'"):
        Profile.model_validate({**data, "skill_levels": {"Rust": "advanced"}})
    with pytest.raises(ValidationError, match="beginner"):
        Profile.model_validate({**data, "skill_levels": {"Python": "expert"}})


def test_a_profile_without_levels_is_still_the_same(profile: Profile) -> None:
    """Or every stored answer of the AI would be paid for again."""
    assert profile.skill_levels == {}
    assert "skill_levels" not in profile.for_assistant()


def test_language_level(profile: Profile) -> None:
    assert profile.language_level("EN") == 4
    assert profile.language_level("de") == 0


def test_example_files_match_the_code() -> None:
    root = Path(__file__).parents[1]
    assert load_profile(root / "profile.example.yaml").name == "Alex Example"
    settings = (root / "src/internship_agent/settings.py").read_text(encoding="utf-8")
    for name in dotenv_values(root / ".env.example"):
        assert f'"{name}"' in settings


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("campus: {lat: 52.1234}", "campus.lon"),
        ("home: {lat: 52.1234, lon: east}", "home.lon"),
        ("home: 52.1234: 21", "line 1"),
    ],
)
def test_a_mistake_is_named_without_the_place(tmp_path, text: str, names: str) -> None:
    """The terminal ends up in screenshots and questions. The coordinates of home must not."""
    path = tmp_path / "profile.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises((ValidationError, yaml.YAMLError)) as caught:
        load_profile(path)
    message = without_values(caught.value)
    assert names in message
    assert "52.1234" not in message and "east" not in message
