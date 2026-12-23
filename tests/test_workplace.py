"""Remote, hybrid or in the office: what the listing says, and what it only seems to say."""

import pytest

from internship_agent.models import Decision
from internship_agent.workplace import is_same_address, place_of, work_plan


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("We work in a hybrid model, 3 days a week in the office", 3),
        ("Hybrid work: 2 days remote, 3 days in the office", 3),
        ("Hybrid work: 3 days in the office and 2 days remote", 3),
        ("Hybrid working: office 2 days, home 3 days", 2),
        ("Hybrid role - at least two days per week from our Warsaw office", 2),
        ("Praca hybrydowa (2 dni w biurze)", 2),
        ("Praca hybrydowa, 3 dni zdalnie i 2 dni w biurze", 2),
        ("tryb hybrydowy, 2-3 dni w tygodniu stacjonarnie", 3),
        ("Model pracy: hybrydowy. Z biura pracujemy 2 dni w tygodniu", 2),
        ("Hybrid work with 2 remote days", None),
        ("Hybrid work. 26 days of holiday. Office with a view", None),
    ],
)
def test_hybrid_work_and_its_days_in_the_office(make_job, text: str, days: int | None) -> None:
    assert work_plan(make_job(description=text)) == ("hybrid", days)


@pytest.mark.parametrize(
    "text",
    [
        "You will build hybrid cloud apps and hybrid models for search",
        "Hybrid apps in React Native. 5 days a week in the office",
        "We offer remote work and a gym",
        "",
    ],
)
def test_other_things_are_called_hybrid_too(make_job, text: str) -> None:
    assert work_plan(make_job(description=text)) == ("office", None)


@pytest.mark.parametrize(
    ("title", "location", "place"),
    [
        ("Data Intern (Hybrid)", "Warszawa", "hybrid"),
        ("Data Intern - hybrydowo", "Warszawa", "hybrid"),
        ("Data Intern", "Warsaw, Hybrid", "hybrid"),
        ("Hybrid Cloud Intern", "Warszawa", "office"),
        ("Intern, Hybrid Mobile Apps", "Warszawa", "office"),
    ],
)
def test_the_title_and_the_place_can_say_it_alone(make_job, title, location, place) -> None:
    job = make_job(title=title, location=location, description="Python")
    assert work_plan(job).place == place


def test_the_source_knows_better_than_the_text(make_job) -> None:
    text = "Hybrid work, 2 days a week in the office"
    assert work_plan(make_job(workplace="office", description=text)) == ("office", None)
    assert work_plan(make_job(workplace="remote", description=text)) == ("remote", None)
    assert work_plan(make_job(workplace="hybrid", description="Python")) == ("hybrid", None)


def test_a_search_engine_calls_hybrid_work_remote(make_job) -> None:
    """It marks a listing as soon as the word stands somewhere, as in '2 days remote'."""
    hybrid = make_job(is_remote=True, description="Hybrid work, 2 days remote")
    assert work_plan(hybrid).place == "hybrid"
    abroad = make_job(is_remote=True, location="Remote, Poland", description="or hybrid work")
    assert work_plan(abroad).place == "remote", "there is no office here to go to"
    berlin = make_job(is_remote=True, location="Berlin", workplace="hybrid")
    assert work_plan(berlin).place == "remote"


def test_an_old_decision_only_knew_remote_work(make_job) -> None:
    old = Decision(keep=True, score=80)
    assert place_of(make_job(is_remote=True), old) == "remote"
    assert place_of(make_job(), old) == place_of(make_job(), None) == "office"
    judged = Decision(keep=True, score=80, workplace="hybrid")
    assert place_of(make_job(is_remote=True), judged) == "hybrid"


@pytest.mark.parametrize(
    ("place", "is_same"),
    [
        ("Złota 59", True),
        ("biuro, ul. ZLOTA 59, 3 pietro", True),
        ("Zlota 5", False),
        ("Prosta 59", False),
        ("Google Meet", False),
        ("", False),
    ],
)
def test_the_place_of_an_interview_is_the_office(place: str, is_same: bool) -> None:
    assert is_same_address(place, "ul. Złota 59, 00-120 Warszawa") is is_same


def test_an_address_without_a_street_or_number_matches_nothing() -> None:
    assert not is_same_address("Warszawa", "Warszawa")
    assert not is_same_address("Prosta", "ul. Prosta, Warszawa")
