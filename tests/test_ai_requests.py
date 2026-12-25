"""What reaches the paid API, what is remembered, and what the usage log contains."""

import json
import sqlite3
from collections.abc import Callable

import anthropic
import pytest

from internship_agent.app import build_assistant
from internship_agent.assistant import ClaudeAssistant, describe
from internship_agent.budget import AiBudget, open_ledger
from internship_agent.errors import (
    AssistantError,
    AssistantUnavailable,
    BudgetExhausted,
    KnownUnusable,
)
from internship_agent.models import Letter
from internship_agent.rules import RuleAssistant
from tests_support import FakeClaude


@pytest.fixture
def fake() -> FakeClaude:
    return FakeClaude()


@pytest.fixture
def make_assistant(make_settings, store, fake, monkeypatch) -> Callable[..., ClaudeAssistant]:
    """The assistant as the program builds it, with the network replaced."""
    monkeypatch.setattr("internship_agent.app.anthropic.Anthropic", fake.client)

    def build(**env: object):
        settings = make_settings(**{"AI_MODE": "economy", **env})
        return build_assistant(settings, AiBudget(store, settings))

    return build


@pytest.fixture
def usage(make_settings, store):
    return lambda: AiBudget(store, make_settings()).usage("day")


def test_free_mode_never_creates_a_client(make_settings, store, monkeypatch) -> None:
    def refuse(**_: object) -> None:
        raise AssertionError("free mode must not touch the AI library")

    monkeypatch.setattr("internship_agent.app.anthropic.Anthropic", refuse)
    settings = make_settings(AI_MODE="free", ANTHROPIC_API_KEY="key")
    assert isinstance(build_assistant(settings, AiBudget(store, settings)), RuleAssistant)


def test_the_same_listing_is_paid_for_once(make_assistant, fake, usage, make_job, profile) -> None:
    first = make_assistant().assess(make_job(), profile)
    assert make_assistant().assess(make_job(), profile) == first, "also after a restart"
    assert len(fake.requests) == 1
    assert (usage().requests, usage().assessments, usage().cache_hits) == (1, 1, 1)


def test_unchanged_facts_are_reused_when_the_week_changes(
    make_assistant, fake, make_job, profile
) -> None:
    """Hours, commute and limits are decided in Python, so they cost no new request."""
    make_assistant().assess(make_job(), profile)
    profile.weekly_busy = {}
    profile.home.lat = 52.3
    profile.max_commute_minutes = 10
    profile.min_score = 90
    profile.phone = "+48 111 111 111"
    make_assistant().assess(make_job(posted_at="2026-12-01T00:00:00Z", lat=52.2, lon=21), profile)
    assert len(fake.requests) == 1


@pytest.mark.parametrize(
    "change",
    [
        lambda job, _: setattr(job, "description", job.description + " 30 hours a week."),
        lambda job, _: setattr(job, "title", "Java Intern"),
        lambda job, _: setattr(job, "location", "Remote"),
        lambda _, profile: profile.skills.append("Docker"),
        lambda _, profile: profile.interests.clear(),
        lambda _, profile: profile.languages.update(pl="B2"),
        lambda _, profile: setattr(profile, "message_language", "tr"),
    ],
)
def test_a_change_that_matters_is_asked_again(
    make_assistant, fake, make_job, profile, change
) -> None:
    job = make_job()
    make_assistant().assess(job, profile)
    change(job, profile)
    make_assistant().assess(job, profile)
    assert len(fake.requests) == 2


def test_model_mode_instructions_and_schema_are_part_of_the_key(
    make_assistant, fake, make_job, profile, monkeypatch
) -> None:
    def ask(**env: object) -> int:
        make_assistant(**env).assess(make_job(), profile)
        return len(fake.requests)

    assert ask() == 1
    assert ask(ASSESS_MODEL="claude-other") == 2
    assert ask(ASSESS_MODEL="claude-haiku-5-5") == 2
    assert ask(AI_MODE="quality") == 3, "quality reads with more effort"
    monkeypatch.setattr(
        "internship_agent.assistant._ASSESS_RULES", "New rules {language} {student}"
    )
    assert ask() == 4
    schema = anthropic.transform_schema

    def with_new_field(form: type) -> dict:
        changed = schema(form)
        changed["properties"]["paid"] = {"type": "boolean"}
        return changed

    monkeypatch.setattr("internship_agent.assistant.anthropic.transform_schema", with_new_field)
    assert ask() == 5


def test_pressing_apply_twice_pays_for_one_letter(make_assistant, fake, make_job, profile) -> None:
    assistant = make_assistant()
    first = assistant.write_letter(make_job(), profile, "en")
    assert assistant.write_letter(make_job(), profile, "en") == first
    assert assistant.write_letter(make_job(), profile, "pl") != first
    assert len(fake.requests) == 2


def test_revisions_use_the_letter_budget(make_assistant, fake, usage, make_job, profile) -> None:
    assistant = make_assistant()
    letter = assistant.write_letter(make_job(), profile, "en")
    for wish in ("shorter", "warmer"):
        letter = assistant.write_letter(make_job(), profile, "en", letter, wish)
    with pytest.raises(BudgetExhausted):
        assistant.write_letter(make_job(), profile, "en", letter, "funnier")
    assert (len(fake.requests), usage().letters) == (3, 3)
    assistant.assess(make_job(), profile)


def test_no_request_leaves_when_the_budget_is_spent(
    make_assistant, fake, make_job, profile
) -> None:
    assistant = make_assistant(AI_ASSESSMENTS_PER_DAY=1)
    known = assistant.assess(make_job(), profile)
    with pytest.raises(BudgetExhausted):
        assistant.assess(make_job(title="Data Intern"), profile)
    assert len(fake.requests) == 1
    assert assistant.assess(make_job(), profile) == known, "known answers stay available"


@pytest.mark.parametrize("status", [429, 500, 529])
def test_one_reserved_call_is_one_request(
    make_assistant, fake, usage, make_job, profile, status
) -> None:
    """The library would send three by itself, and two of them would not be counted."""
    fake.status = status
    with pytest.raises(AssistantError):
        make_assistant().assess(make_job(), profile)
    assert len(fake.requests) == 1
    assert (usage().assessments, usage().failed) == (1, 1)
    fake.status = 200
    make_assistant().assess(make_job(), profile)
    assert len(fake.requests) == 2, "a passing outage is not remembered as an answer"


@pytest.mark.parametrize(
    ("status", "kind"), [(401, "key"), (402, "credit"), (403, "permission"), (404, "model")]
)
def test_lasting_problems_are_told_apart(
    make_assistant, fake, store, make_job, profile, status, kind
) -> None:
    fake.status = status
    with pytest.raises(AssistantUnavailable) as caught:
        make_assistant().assess(make_job(), profile)
    assert caught.value.kind == kind
    assert store.get_meta("ai_problem_kind") == kind, "the dashboard shows this, not the message"


def test_no_connection(make_assistant, fake, usage, make_job, profile) -> None:
    fake.offline = True
    with pytest.raises(AssistantUnavailable, match="could not reach"):
        make_assistant().assess(make_job(), profile)
    assert usage().assessments == 1, "it may have been lost after Claude had read it"


@pytest.mark.parametrize("is_broken_profile", [False, True])
def test_missing_credentials_are_explained_and_cost_nothing(
    make_settings, store, usage, make_job, profile, monkeypatch, is_broken_profile
) -> None:
    """The real library: it fails when the request is made, or already when it is set up."""
    if not is_broken_profile:
        monkeypatch.setattr("anthropic._client.default_credentials", lambda **_: None)
    settings = make_settings(AI_MODE="economy")
    assistant = build_assistant(settings, AiBudget(store, settings))
    with pytest.raises(AssistantUnavailable, match="no Claude sign-in"):
        assistant.assess(make_job(), profile)
    assert (usage().assessments, usage().requests) == (0, 0)


@pytest.mark.parametrize(
    ("text", "stop_reason", "expected"),
    [
        ("not json", "end_turn", "expected format"),
        ('{"skill_match": "very high"}', "end_turn", "expected format"),
        ("", "refusal", "refusal"),
        ('{"is_internship": tr', "max_tokens", "cut off at 4000 tokens"),
    ],
)
def test_useless_answers_are_counted_and_not_bought_again(
    make_assistant, fake, usage, make_job, profile, text, stop_reason, expected
) -> None:
    fake.text, fake.stop_reason = text, stop_reason
    with pytest.raises(AssistantError, match=expected):
        make_assistant().assess(make_job(), profile)
    assert (usage().failed, usage().tokens.input, usage().tokens.output) == (1, 1000, 200)
    with pytest.raises(KnownUnusable):
        make_assistant().assess(make_job(), profile)
    assert (len(fake.requests), usage().cache_hits) == (1, 0)

    fake.text, fake.stop_reason = None, "end_turn"
    make_assistant(ASSESS_MAX_TOKENS=6000).assess(make_job(), profile)
    assert len(fake.requests) == 2, "a higher limit is a new question"


def test_a_failed_letter_can_be_asked_for_again(make_assistant, fake, make_job, profile) -> None:
    fake.stop_reason = "refusal"
    with pytest.raises(AssistantError):
        make_assistant().write_letter(make_job(), profile, "en")
    fake.stop_reason = "end_turn"
    assert make_assistant().write_letter(make_job(), profile, "en")


def test_tokens_of_a_model_that_declined_are_added(
    make_assistant, make_settings, store, fake, make_job, profile
) -> None:
    """After a server-side fallback, the totals cover only the model that answered."""
    run = {"cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    fake.usage = {
        "input_tokens": 900,
        "output_tokens": 300,
        "iterations": [
            {"type": "message", "model": "big", "input_tokens": 800, "output_tokens": 50, **run},
            {
                "type": "fallback_message", "model": "small",
                "input_tokens": 900, "output_tokens": 300, **run,
            },
        ],
    }  # fmt: skip
    make_assistant(AI_PRICES="big:10/100,small:1/10").write_letter(make_job(), profile, "en")
    usage = AiBudget(store, make_settings()).usage("day")
    assert (usage.letters, usage.requests) == (1, 2)
    assert (usage.tokens.input, usage.tokens.output) == (1700, 350)
    assert usage.cost_usd == pytest.approx((800 * 10 + 50 * 100 + 900 * 1 + 300 * 10) / 1e6)


def test_output_limits_come_from_settings(make_assistant, fake, make_job, profile) -> None:
    make_assistant().assess(make_job(), profile)
    make_assistant().write_letter(make_job(), profile, "en")
    make_assistant(LETTER_MAX_TOKENS=3000).write_letter(make_job(), profile, "en")
    assert [request["max_tokens"] for request in fake.requests] == [4000, 8000, 3000]


def test_the_usage_log_holds_no_private_text(
    make_settings, fake, make_job, profile, monkeypatch
) -> None:
    monkeypatch.setattr("internship_agent.app.anthropic.Anthropic", fake.client)
    profile.about = "SECRET-ABOUT"
    settings = make_settings(AI_MODE="economy", ANTHROPIC_API_KEY="sk-SECRET")
    ledger = open_ledger(settings)
    assistant = build_assistant(settings, AiBudget(ledger, settings))
    job = make_job(description="SECRET-LISTING")
    assistant.assess(job, profile)
    assistant.write_letter(job, profile, "en", Letter(subject="s", body="SECRET-DRAFT"), "SECRET")
    ledger.close()
    assert "SECRET-ABOUT" in json.dumps(fake.requests), "it was really part of the request"

    db = sqlite3.connect(settings.database)
    dump = "\n".join(db.iterdump())
    columns = [row[1] for row in db.execute("PRAGMA table_info(ai_calls)")]
    db.close()
    assert "SECRET" not in dump
    assert "test-key-123" not in dump
    assert columns == [
        "id", "started_at", "model", "operation", "status", "requests", "input_tokens",
        "output_tokens", "cache_read_tokens", "cache_write_tokens", "cost_usd",
    ]  # fmt: skip


def test_only_legal_notices_are_left_out(make_job) -> None:
    kept = [
        "Python and SQL, 20 hours per week.",
        "Fluent Polish. We are an equal opportunity employer.",
        "You will work on privacy tools and fraud detection.",
        "Długi opis. " * 2000,
    ]
    notices = [
        "We are an equal opportunity employer and do not discriminate on the basis of race.",
        "Please see our Candidate Privacy Notice.",
        "Administratorem Twoich danych osobowych jest Zmyślona Firma.",
        "Wyrażam zgodę na przetwarzanie moich danych osobowych.",
    ]
    text = describe(make_job(description="\n".join([*kept, *notices])))
    assert all(line in text for line in kept), "nothing is cut, however long it is"
    assert not any(line in text for line in notices)
