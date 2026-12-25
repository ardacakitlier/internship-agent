"""A whole search in each AI mode, and what happens when the AI cannot be used."""

import pytest

from internship_agent.errors import (
    AssistantError,
    AssistantUnavailable,
    BudgetExhausted,
    KnownUnusable,
)
from internship_agent.pipeline import search
from internship_agent.profile import WEEKDAYS, BusyBlock
from internship_agent.rules import RuleAssistant
from test_pipeline import NoCommute, Reader, Source

GOOD = "Python, SQL and backend."
UNCLEAR = "Join our friendly team."
CONFLICT = "Python, SQL and backend. Fluent Polish is required."


def run(jobs, store, profile, assistant, read_conflicts=False):
    return search(
        [Source(*jobs)], store, profile, assistant, NoCommute(), lambda _: None, read_conflicts
    )


def titles(jobs) -> list[str]:
    return [stored.job.title for stored in jobs]


@pytest.fixture
def three(make_job):
    return [
        make_job(title="Conflict Intern", description=CONFLICT),
        make_job(title="Unclear Intern", description=UNCLEAR),
        make_job(title="Good Intern", description=GOOD),
    ]


def test_rules_offer_but_never_drop_for_good(store, profile, three) -> None:
    result = run(three, store, profile, RuleAssistant())
    assert titles(result.offers) == ["Good Intern"]
    assert result.offers[0].decision.by_rules
    assert store.jobs("rejected") == []
    assert (result.undecided, result.not_assessed) == (2, 0)
    assert run(three, store, profile, RuleAssistant()).undecided == 0, "said once, not every day"


def test_undecided_listings_follow_the_profile(store, profile, three) -> None:
    run(three, store, profile, RuleAssistant())
    profile.languages["pl"] = "C1"
    offers = run([], store, profile, RuleAssistant()).offers
    assert sorted(titles(offers)) == ["Conflict Intern", "Good Intern"]


def test_the_ai_reads_the_most_promising_first(store, profile, three, make_assessment) -> None:
    asked: list[str] = []

    def answer(job):
        asked.append(job.title)
        return make_assessment()

    reader = Reader(answer)
    result = run(three, store, profile, reader)
    assert asked == ["Good Intern", "Unclear Intern"], "no request for a clear conflict"
    assert (len(result.offers), result.undecided, result.not_assessed) == (2, 1, 0)

    run([], store, profile, reader, read_conflicts=True)
    assert asked[2:] == ["Conflict Intern"], "quality mode checks it, last"


def test_listings_go_on_when_the_budget_is_spent(store, profile, make_job, make_assessment) -> None:
    """Listings beyond the budget are offered by the rules or kept, but never dropped."""
    left = 1

    def answer(_):
        nonlocal left
        left -= 1
        return make_assessment(skill_match=61) if left >= 0 else BudgetExhausted("day")

    jobs = [make_job(title=f"Good {n} Intern", description=GOOD) for n in range(3)]
    jobs.append(make_job(title="Unclear Intern", description=UNCLEAR))
    result = run(jobs, store, profile, Reader(answer))
    assert [offer.decision.by_rules for offer in result.offers] == [False, True, True]
    assert (result.not_assessed, result.undecided) == (3, 1)
    assert "daily AI limit" in result.assistant_error
    assert store.jobs("rejected") == []

    # The next day the unclear one gets its turn.
    for offer in result.offers:
        store.set_status(offer.id, "offered")
    again = run([], store, profile, Reader(lambda _: make_assessment()))
    assert titles(again.offers) == ["Unclear Intern"]
    assert not again.offers[0].decision.by_rules


def test_known_answers_are_used_after_the_budget_is_spent(
    store, profile, make_job, make_assessment
) -> None:
    jobs = [make_job(title=f"{n} Intern", description=GOOD) for n in range(6)]
    known = "5 Intern"
    reader = Reader(
        lambda job: make_assessment() if job.title == known else BudgetExhausted("month")
    )
    result = run(jobs, store, profile, reader)
    assert reader.calls == 6
    assert titles(result.offers)[0] == known


def test_a_lasting_problem_stops_the_requests_at_once(store, profile, make_job) -> None:
    jobs = [make_job(title=f"{n} Intern", description=GOOD) for n in range(4)]
    reader = Reader(lambda _: AssistantUnavailable("no sign-in"))
    result = run(jobs, store, profile, reader)
    assert reader.calls == 1
    assert (len(result.offers), result.not_assessed) == (4, 4), "the search still gives results"
    assert result.assistant_error == "no sign-in"


def test_one_unreadable_listing_does_not_stop_the_others(
    store, profile, make_job, make_assessment
) -> None:
    jobs = [make_job(title=f"{n} Intern", description=GOOD) for n in range(6)]
    odd = Reader(lambda job: AssistantError("odd") if int(job.title[0]) % 2 else make_assessment())
    assert run(jobs, store, profile, odd).not_assessed == 3
    assert odd.calls == 6


def test_a_listing_known_to_be_unreadable_is_not_reported_every_day(
    store, profile, make_job
) -> None:
    jobs = [make_job(title=f"{n} Intern", description=UNCLEAR) for n in range(5)]
    reader = Reader(lambda _: KnownUnusable("before"))
    result = run(jobs, store, profile, reader)
    assert reader.calls == 5
    assert (result.not_assessed, result.assistant_error, result.undecided) == (0, "", 5)


def test_a_waiting_offer_is_checked_against_todays_timetable(
    store, profile, make_job, make_assessment
) -> None:
    profile.max_offers_per_day = 1
    jobs = [make_job(title=f"{n} Intern") for n in (1, 2)]
    reader = Reader(lambda _: make_assessment(weekly_hours=20))
    (offer,) = run(jobs, store, profile, reader).offers
    store.set_status(offer.id, "offered")
    full_day = [BusyBlock.parse("08:00-18:00 classes")]
    profile.weekly_busy = {day: full_day for day in WEEKDAYS}
    assert run([], store, profile, reader).offers == []
    assert reader.calls == 2, "the listing itself did not change, so nothing was asked"
    assert len(store.jobs("rejected")) == 1


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Fluent Polish", ["pl"]),
        ("Fluent English and Polish", ["en", "pl"]),
        ("Fluency in Polish and English is required.", ["pl", "en"]),
        ("Znasz język polski i angielski na poziomie min. B2.", ["pl", "en"]),
        ("Biegła znajomość języka polskiego w mowie i piśmie", ["pl"]),
        ("German (C1)", ["de"]),
        ("Fluent English and basic Polish", ["en", "pl"]),
        ("Fluent English. Polish is a plus.", ["en"]),
        ("Fluent English, Polish welcome", ["en"]),
        ("Polish is a plus.\nFluent German", ["de"]),
        ("What would be a plus\nFluent German", []),
        ("Dodatkowym atutem będzie\nGerman B2", []),
        ("Experience with Docker is a plus.\nFluent Polish", ["pl"]),
        ("Fluent German required, Polish is a plus", ["de"]),
        ("Fluent English required, nice to have: Polish, German C1", ["en"]),
        ("Polish is not required, German B2 is a plus", []),
        ("Nice to have:\nFluent German\nFrench C1", []),
        ("Nice to have:\nFluent German\nRequirements:\nFluent Polish", ["pl"]),
        ("Polish B1 is enough, fluent English", ["pl", "en"]),
        ("B2B contract. Polish company.", []),
    ],
)
def test_only_clear_language_demands_count(profile, make_job, text, expected) -> None:
    facts = RuleAssistant().assess(make_job(description=text), profile)
    assert [need.code for need in facts.required_languages] == expected


@pytest.mark.parametrize(
    ("text", "hours"),
    [
        ("30 hours per week", 30),
        ("20-40 hours per week", 20),
        ("od 20 do 40 godzin tygodniowo", 20),
        ("30 godzin na tydzień", 30),
        ("Full-time, 40 hours a week, or 24 hours a week for students", 24),
        ("up to 40 hours per week", None),
        ("maks. 40 godzin w tygodniu", None),
        ("26 days of holiday", None),
    ],
)
def test_the_fewest_accepted_hours_count(profile, make_job, text, hours) -> None:
    assert RuleAssistant().assess(make_job(description=text), profile).weekly_hours == hours


def test_polish_template(profile, make_job) -> None:
    letter = RuleAssistant().write_letter(make_job(), profile, "pl")
    assert letter.subject == "Aplikacja: Python Intern"
    assert letter.body.startswith("Dzień dobry")
    assert "Example University" in letter.body
