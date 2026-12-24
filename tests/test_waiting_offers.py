"""Listings the AI accepted on a day that already had enough offers.

They wait for a later search. By then the student, the settings or the listing may have changed,
so the old answer counts only while the same question would be asked again. These tests use the
real `ClaudeAssistant` and `AiBudget`; only the API itself is a pretend one.
"""

from datetime import UTC, datetime, timedelta

import pytest

from internship_agent import assistant as assistant_module
from internship_agent.app import build_assistant
from internship_agent.budget import AiBudget
from internship_agent.pipeline import SearchResult, search
from internship_agent.profile import WEEKDAYS, BusyBlock
from internship_agent.store import Store, StoredJob
from test_pipeline import NoCommute, Source
from tests_support import FakeClaude

NOON = datetime(2026, 11, 10, 11, tzinfo=UTC)


class Installation:
    """One student's program, which can be closed, set up differently and started again."""

    def __init__(self, tmp_path, make_settings, profile, claude: FakeClaude) -> None:
        self.claude = claude
        self.profile = profile
        self.now = NOON
        self._make_settings = make_settings
        self._path = tmp_path / "agent.db"
        self.start(AI_MODE="economy")

    def start(self, **env: object) -> None:
        self.settings = self._make_settings(**env)
        self.store = Store(self._path)
        self.budget = AiBudget(self.store, self.settings, lambda: self.now)
        self._assistant = build_assistant(self.settings, self.budget)

    def restart(self, **env: object) -> None:
        self.store.close()
        self.start(**env)

    def search(self, *jobs, commute=None) -> SearchResult:
        result = search(
            [Source(*jobs)], self.store, self.profile, self._assistant,
            commute or NoCommute(), lambda _: None, self.settings.ai_mode == "quality",
        )  # fmt: skip
        for offer in result.offers:
            self.store.set_status(offer.id, "offered")
        return result

    @property
    def requests(self) -> int:
        return len(self.claude.requests)

    def waiting(self) -> StoredJob:
        (stored,) = self.store.jobs("new")
        return stored


def listing(make_job, number: int, **changes: object):
    values = {
        "source": "greenhouse",
        "provider_id": f"greenhouse:{number}",
        "title": f"Backend Intern {number}",
        "url": f"https://x.example/{number}",
        "description": "Python, SQL and backend.",
    }
    return make_job(**values | changes)


@pytest.fixture
def program(tmp_path, monkeypatch, make_settings, profile, make_job) -> Installation:
    """Two good listings were read by the AI. One was offered, and the other is waiting."""
    profile.max_offers_per_day = 1
    claude = FakeClaude()
    monkeypatch.setattr("internship_agent.app.anthropic.Anthropic", claude.client)
    program = Installation(tmp_path, make_settings, profile, claude)
    result = program.search(listing(make_job, 1), listing(make_job, 2))
    assert (len(result.offers), program.requests) == (1, 2)
    assert program.waiting().decision.keep
    return program


def the_offer(result: SearchResult) -> StoredJob:
    (offer,) = result.offers
    return offer


def test_nothing_changed_so_nothing_is_paid(program) -> None:
    program.restart()
    offer = the_offer(program.search())
    assert offer.job.title == "Backend Intern 2"
    assert offer.decision.score == 88
    assert not offer.decision.by_rules
    assert program.requests == 2
    today = program.budget.usage("day")
    assert (today.assessments, today.cache_hits) == (2, 1), "reuse is not charged to the limit"


def test_new_skills_are_read_against_the_waiting_listing(program) -> None:
    program.profile.skills.append("Rust")
    program.claude.assessment["skill_match"] = 95
    offer = the_offer(program.search())
    assert program.requests == 3
    assert "Rust" in program.claude.requests[-1]["system"]
    assert offer.decision.score == 95, "the new answer counts, not the old one"
    assert not offer.decision.by_rules


@pytest.mark.parametrize(
    "change",
    [
        {"languages": {"en": "B2", "pl": "C1"}},
        {"interests": ["compilers"]},
        {"about": "I would like to work on databases."},
    ],
)
def test_other_facts_about_the_student_count_too(program, change) -> None:
    for name, value in change.items():
        setattr(program.profile, name, value)
    assert not the_offer(program.search()).decision.by_rules
    assert program.requests == 3


def test_another_model_reads_the_waiting_listing_again(program) -> None:
    program.restart(ASSESS_MODEL="claude-sonnet-5-6")
    assert not the_offer(program.search()).decision.by_rules
    assert program.requests == 3
    assert program.claude.requests[-1]["model"] == "claude-sonnet-5-6"


def test_new_instructions_ask_again(program, monkeypatch) -> None:
    rules = assistant_module._ASSESS_RULES + "\nBe strict."
    monkeypatch.setattr(assistant_module, "_ASSESS_RULES", rules)
    program.search()
    assert program.requests == 3


def test_a_new_answer_format_asks_again(program, monkeypatch) -> None:
    original = assistant_module.anthropic.transform_schema

    def changed(form):
        return original(form) | {"description": "version 2"}

    monkeypatch.setattr(assistant_module.anthropic, "transform_schema", changed)
    program.search()
    assert program.requests == 3


def test_an_edited_listing_is_read_again(program, make_job) -> None:
    program.search(listing(make_job, 2, description="Python, SQL and Kafka."))
    assert program.requests == 3
    assert "Kafka" in program.claude.requests[-1]["messages"][0]["content"]


def test_a_worse_second_answer_is_respected(program) -> None:
    program.profile.skills = ["Drawing"]
    program.claude.assessment["skill_match"] = 20
    assert program.search().offers == []
    asked = program.requests
    assert program.waiting().decision.score == 20
    assert program.store.jobs("rejected") == [], "missing skills can be learned"
    program.search()
    assert program.requests == asked, "the answer is known, so it costs nothing to keep the listing"


def test_the_answer_comes_back_with_the_old_profile(program) -> None:
    program.profile.max_offers_per_day = 0
    program.profile.skills.append("Rust")
    program.search()
    program.profile.skills.remove("Rust")
    program.search()
    assert program.requests == 3, "both answers are known now"


class LongWay:
    def minutes_to(self, target: object) -> int:
        return 44


def test_python_decides_the_rest_without_a_request(program) -> None:
    program.profile.max_offers_per_day = 0
    program.profile.weekly_busy = {}
    program.profile.max_commute_minutes = 50
    program.search(commute=LongWay())
    waiting = program.waiting()
    assert waiting.decision.commute_minutes == 44, "decided again with today's facts"
    assert waiting.decision.keep
    program.profile.min_score = 95
    program.search()
    below = program.waiting().decision
    assert not below.keep and any("88" in reason for reason in below.cons), "the new minimum"
    program.profile.min_score = 60
    assert len(program.search().offers) == 0 and program.waiting().decision.keep, "not lost"
    assert program.requests == 2


def test_a_full_timetable_needs_no_request(program, make_job) -> None:
    program.claude.assessment["weekly_hours"] = 20
    program.profile.max_offers_per_day = 0
    program.search(listing(make_job, 3))
    assert program.requests == 3
    program.profile.weekly_busy = {day: [BusyBlock.parse("08:00-18:00 x")] for day in WEEKDAYS}
    program.search()
    (rejected,) = program.store.jobs("rejected")
    assert rejected.job.title == "Backend Intern 3"
    assert program.requests == 3


@pytest.mark.parametrize(
    ("limits", "period"),
    [
        ({"AI_ASSESSMENTS_PER_DAY": 2}, "daily"),
        ({"AI_ASSESSMENTS_PER_DAY": 9, "AI_ASSESSMENTS_PER_MONTH": 2}, "monthly"),
    ],
)
def test_without_budget_the_rules_stand_in_and_say_so(program, limits, period) -> None:
    program.restart(**limits)
    program.profile.skills.append("Rust")
    result = program.search()
    assert program.requests == 2, "the limit holds"
    offer = the_offer(result)
    assert offer.decision.by_rules, "not shown as if the AI had read it today"
    assert offer.assessment.skill_match != 88
    assert result.not_assessed == 1
    assert f"{period} AI limit" in result.assistant_error


def test_many_outdated_answers_stay_within_the_limit(program, make_job) -> None:
    program.profile.max_offers_per_day = 0
    program.search(*(listing(make_job, n) for n in range(3, 9)))
    assert program.requests == 8
    program.now += timedelta(days=1)
    program.restart(AI_ASSESSMENTS_PER_DAY=4)
    program.profile.skills.append("Rust")
    for _ in range(3):
        program.search()
    assert program.requests == 12, "four on that day, although seven answers are outdated"
    by_rules = [stored.decision.by_rules for stored in program.store.jobs("new")]
    assert sorted(by_rules) == [False] * 4 + [True] * 3


def test_without_budget_an_unclear_listing_waits_for_the_ai(program) -> None:
    program.restart(AI_ASSESSMENTS_PER_DAY=2)
    program.profile.skills = ["Rust"]
    program.profile.interests = []
    result = program.search()
    assert (result.offers, result.not_assessed, result.undecided) == ([], 1, 1)
    assert program.waiting().decision.by_rules
    assert program.search().undecided == 0, "said once"
    assert program.requests == 2

    program.now += timedelta(days=1)
    offer = the_offer(program.search())
    assert not offer.decision.by_rules
    assert program.requests == 3


def test_a_known_answer_needs_no_connection(program, make_job) -> None:
    """Also when a more promising new listing is tried first, and the search then stops asking."""
    program.profile.max_offers_per_day = 0
    program.search(listing(make_job, 3, description="Join our team."))
    assert program.requests == 3
    program.claude.offline = True
    program.profile.max_offers_per_day = 9
    result = program.search(listing(make_job, 4))
    assert program.requests == 4, "only the new listing was tried"
    assert result.not_assessed == 1
    by_rules = {offer.job.title[-1]: offer.decision.by_rules for offer in result.offers}
    assert by_rules == {"2": False, "3": False, "4": True}


def test_a_known_answer_counts_more_than_keywords(program, make_job) -> None:
    """The AI saw no fixed hours. Rules that see some must not take the listing back."""
    program.profile.max_offers_per_day = 0
    flexible = "Python, SQL and backend. Most of us work 40 hours per week, you choose yours."
    program.profile.weekly_busy = {}
    program.search(listing(make_job, 3, description=flexible))
    assert program.requests == 3
    program.profile.weekly_busy = {day: [BusyBlock.parse("08:00-18:00 x")] for day in WEEKDAYS}
    program.search()
    assert [stored.decision.by_rules for stored in program.store.jobs("new")] == [False, False]
    assert program.requests == 3


def test_free_mode_does_not_pass_on_an_old_answer(program) -> None:
    program.profile.max_offers_per_day = 0
    program.restart(AI_MODE="free")
    program.search()
    assert program.waiting().decision.by_rules
    program.restart(AI_MODE="economy")
    program.search()
    assert not program.waiting().decision.by_rules
    assert program.requests == 2, "the paid answer was not lost"


def test_a_waiting_listing_from_an_older_version_is_read_properly(program) -> None:
    """Version 1 kept no answers, and did not note whether the rules or the AI had read it."""
    with program.store._db as db:
        db.execute("DELETE FROM ai_answers")
    assert not the_offer(program.search()).decision.by_rules
    assert program.requests == 3


def test_offers_and_applications_stay_as_they_are(program) -> None:
    (offered,) = program.store.jobs("offered")
    program.store.set_status(offered.id, "applied")
    before = program.store.job(offered.id)
    program.profile.skills.append("Rust")
    program.restart(ASSESS_MODEL="claude-sonnet-5-6")
    program.search()
    assert program.store.job(offered.id) == before
    assert program.requests == 3
