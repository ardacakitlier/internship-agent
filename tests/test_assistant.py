import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import anthropic
import httpx2
import pytest

from internship_agent.assistant import ClaudeAssistant
from internship_agent.budget import AiBudget
from internship_agent.errors import AssistantError
from internship_agent.models import Letter
from internship_agent.rules import RuleAssistant
from internship_agent.settings import CallLimits, load_settings
from internship_agent.store import Store

LIMITS = {"assess_limits": CallLimits(100, 100), "letter_limits": CallLimits(100, 100)}


def claude(respond: Callable[[dict], tuple[int, dict]]) -> tuple[ClaudeAssistant, list[dict]]:
    requests: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        requests.append({"headers": dict(request.headers), **body})
        status, answer = respond(body)
        return httpx2.Response(status, json=answer)

    client = anthropic.Anthropic(
        api_key="test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    settings = replace(load_settings(Path(__file__).parent), **LIMITS)
    budget = AiBudget(Store(":memory:"), settings)
    return ClaudeAssistant(lambda: client, "claude-haiku-5-5", "claude-opus-5-6", budget), requests


def answer(content: object, stop_reason: str = "end_turn") -> tuple[int, dict]:
    text = content if isinstance(content, str) else json.dumps(content)
    return 200, {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "test",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def error(status: int, kind: str) -> tuple[int, dict]:
    return status, {"type": "error", "error": {"type": kind, "message": "details"}}


def test_assess_request_and_answer(profile, make_job, make_assessment) -> None:
    facts = make_assessment(required_languages=[{"code": "pl", "level": "B2"}])
    assistant, requests = claude(lambda _: answer(facts.model_dump()))
    assert assistant.assess(make_job(), profile) == facts
    (request,) = requests
    assert request["model"] == "claude-haiku-5-5"
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["effort"] == "low"
    sent = json.dumps(request["system"]) + json.dumps(request["messages"])
    for private in ("alex@example.com", "+48", "52.2206"):
        assert private not in sent


def test_letter_revision_sends_the_draft_and_the_wish(profile, make_job) -> None:
    letter = Letter(subject="S", body="B")
    assistant, requests = claude(lambda _: answer(letter.model_dump()))
    draft = Letter(subject="Old subject", body="Old body")
    assert assistant.write_letter(make_job(), profile, "en", draft, "shorter") == letter
    (request,) = requests
    assert request["model"] == "claude-opus-5-6"
    assert request["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in request["headers"]["anthropic-beta"]
    task = request["messages"][0]["content"]
    assert "Old body" in task
    assert "shorter" in task


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (error(401, "authentication_error"), "API key"),
        (error(404, "not_found_error"), "model name"),
        (error(429, "rate_limit_error"), "rate limit"),
        (error(500, "api_error"), "Claude API"),
        (answer("not json"), "expected format"),
        (answer("", stop_reason="refusal"), "."),
        (answer('{"subject": "S"', stop_reason="max_tokens"), "."),
    ],
)
def test_problems_become_readable_errors(profile, make_job, response, expected) -> None:
    assistant, _ = claude(lambda _: response)
    with pytest.raises(AssistantError, match=expected):
        assistant.write_letter(make_job(), profile, "en")


def test_rules_work_without_ai(profile, make_job) -> None:
    job = make_job(
        description="Python, SQL, backend. Min. 20 godzin w tygodniu. ul. Prosta 51. "
        "Wymagamy: język polski biegle."
    )
    facts = RuleAssistant().assess(job, profile)
    assert facts.skill_match == 30 + 44 + 5
    assert facts.weekly_hours == 20
    assert facts.office_address == "ul. Prosta 51"
    assert [need.code for need in facts.required_languages] == ["pl"]


def test_rules_do_not_match_inside_words(profile, make_job) -> None:
    job = make_job(title="Intern", description="MySQLite and Pythonic")
    assert RuleAssistant().assess(job, profile).skill_match == 30


def test_fixed_letter_uses_only_the_profile(profile, make_job) -> None:
    letter = RuleAssistant().write_letter(make_job(), profile, "en")
    assert "Example University" in letter.body
    with pytest.raises(AssistantError, match="needs Claude"):
        RuleAssistant().write_letter(make_job(), profile, "en", letter, "shorter")
