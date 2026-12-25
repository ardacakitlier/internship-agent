"""AI modes, limits, and what happens to an .env written before they existed."""

import pytest

from internship_agent.settings import CallLimits, Price, SettingsError


@pytest.mark.parametrize(
    ("env", "mode"),
    [
        ({}, "free"),
        ({"USE_CLAUDE": "false"}, "free"),
        ({"USE_CLAUDE": "true"}, "economy"),
        ({"USE_CLAUDE": "true", "AI_MODE": ""}, "economy"),
        ({"USE_CLAUDE": "true", "AI_MODE": "free"}, "free"),
        ({"USE_CLAUDE": "false", "AI_MODE": "quality"}, "quality"),
        ({"AI_MODE": " Economy "}, "economy"),
    ],
)
def test_ai_mode_and_the_older_switch(make_settings, env, mode) -> None:
    settings = make_settings(**env)
    assert settings.ai_mode == mode
    assert settings.use_claude is (mode != "free")


def test_a_key_alone_starts_nothing_paid(make_settings) -> None:
    assert make_settings(ANTHROPIC_API_KEY="key").ai_mode == "free"


@pytest.mark.parametrize(
    ("mode", "assessments", "letters"),
    [
        ("free", CallLimits(0, 0), CallLimits(0, 0)),
        ("economy", CallLimits(10, 200), CallLimits(3, 60)),
        ("quality", CallLimits(30, 600), CallLimits(10, 200)),
    ],
)
def test_default_limits(make_settings, mode, assessments, letters) -> None:
    settings = make_settings(AI_MODE=mode)
    assert (settings.assess_limits, settings.letter_limits) == (assessments, letters)


def test_limits_can_be_changed(make_settings) -> None:
    settings = make_settings(
        AI_MODE="economy",
        AI_ASSESSMENTS_PER_DAY=4,
        AI_LETTERS_PER_DAY=0,
        AI_LETTERS_PER_MONTH=9,
        ASSESS_MAX_TOKENS=2500,
    )
    assert settings.assess_limits == CallLimits(4, 80), "the month follows the day"
    assert settings.letter_limits == CallLimits(0, 9)
    assert (settings.assess_max_tokens, settings.letter_max_tokens) == (2500, 8000)


@pytest.mark.parametrize(
    ("given", "used"),
    [("", "08:00"), ("7:05", "07:05"), ("23:59", "23:59"), ("off", None), ("OFF", None)],
)
def test_time_of_the_daily_search(make_settings, given: str, used: str | None) -> None:
    assert make_settings(RUN_AT=given).run_at == used


@pytest.mark.parametrize("value", ["8", "08.30", "24:00", "12:60", "morning", "08:00:00"])
def test_a_strange_time_is_explained(make_settings, value: str) -> None:
    with pytest.raises(SettingsError, match=f"RUN_AT={value}"):
        make_settings(RUN_AT=value)


def test_prices_are_never_guessed(make_settings) -> None:
    assert make_settings().prices == {}
    settings = make_settings(AI_PRICES="model-a:1/5, model-b: 2 / 10 / 0.2 / 2.5")
    assert settings.prices == {"model-a": Price(1, 5), "model-b": Price(2, 10, 0.2, 2.5)}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AI_MODE", "cheap"),
        ("AI_ASSESSMENTS_PER_DAY", "-1"),
        ("AI_ASSESSMENTS_PER_DAY", "ten"),
        ("AI_LETTERS_PER_MONTH", "1.5"),
        ("ASSESS_MAX_TOKENS", "100"),
        ("LETTER_MAX_TOKENS", "64000"),
        ("AI_BUDGET_TIMEZONE", "Warsaw"),
        ("AI_BUDGET_TIMEZONE", "../secrets"),
        ("AI_PRICES", "model-a:1"),
        ("AI_PRICES", "model-a:1/2/3"),
        ("AI_PRICES", "model-a:1.2.3/4"),
        ("AI_PRICES", "0.10"),
    ],
)
def test_unclear_values_are_refused_by_name(make_settings, name, value) -> None:
    """Falling back to a default could spend more than the student meant to."""
    with pytest.raises(SettingsError, match=name):
        make_settings(**{name: value})
