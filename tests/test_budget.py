"""The limits hold across restarts, midnight, failures and programs running at the same time."""

import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from internship_agent.budget import AiBudget, Attempt, open_ledger
from internship_agent.errors import BudgetExhausted
from internship_agent.store import Store, Tokens
from internship_agent.texts import Texts


class Clock:
    def __init__(self, moment: str) -> None:
        self.now = datetime.fromisoformat(moment)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock("2026-12-23T10:00:00+01:00")


@pytest.fixture
def make_budget(make_settings, store, clock) -> Callable[..., AiBudget]:
    def build(ledger: Store | None = None, **env: object) -> AiBudget:
        settings = make_settings(**{"AI_MODE": "economy", **env})
        return AiBudget(ledger or store, settings, clock)

    return build


def spend(budget: AiBudget, operation="assessment", most=100) -> int:
    """Ask until the budget says no, and return how many requests it allowed."""
    for done in range(most):
        try:
            budget.finish(budget.reserve(operation, "m"), "ok")
        except BudgetExhausted:
            return done
    return most


def test_daily_limits_of_each_mode(make_settings, clock) -> None:
    for mode, assessments, letters in (("economy", 10, 3), ("quality", 30, 10)):
        budget = AiBudget(Store(":memory:"), make_settings(AI_MODE=mode), clock)
        assert (spend(budget), spend(budget, "letter")) == (assessments, letters)


def test_free_mode_allows_nothing(make_budget) -> None:
    budget = make_budget(AI_MODE="free")
    assert (spend(budget), spend(budget, "letter")) == (0, 0)


def test_letters_and_revisions_share_one_limit(make_budget) -> None:
    budget = make_budget()
    budget.reserve("letter", "m")
    budget.reserve("revision", "m")
    budget.reserve("revision", "m")
    for operation in ("letter", "revision"):
        with pytest.raises(BudgetExhausted, match="day"):
            budget.reserve(operation, "m")
    assert spend(budget) == 10, "assessments have their own limit"


def test_monthly_limit(make_budget, clock) -> None:
    budget = make_budget(AI_ASSESSMENTS_PER_MONTH=15)
    assert spend(budget) == 10
    clock.now += timedelta(days=1)
    assert spend(budget) == 5
    clock.now += timedelta(days=1)
    with pytest.raises(BudgetExhausted) as error:
        budget.reserve("assessment", "m")
    assert error.value.period == "month"
    clock.now = datetime.fromisoformat("2027-01-01T00:00:00+01:00")
    assert spend(budget) == 10


def test_a_restart_does_not_give_new_requests(make_settings, clock) -> None:
    settings = make_settings(AI_MODE="economy")
    for allowed in (10, 0):
        ledger = open_ledger(settings)
        assert spend(AiBudget(ledger, settings, clock)) == allowed
        ledger.close()


def test_a_request_that_never_finished_is_counted(make_budget) -> None:
    """The program was closed while waiting, so it is unknown whether Claude was paid."""
    budget = make_budget(AI_ASSESSMENTS_PER_DAY=2)
    budget.reserve("assessment", "m")
    assert spend(budget) == 1


def test_failures_count_but_unsent_requests_do_not(make_budget) -> None:
    budget = make_budget(AI_ASSESSMENTS_PER_DAY=2)
    budget.finish(budget.reserve("assessment", "m"), "unsent")
    budget.finish(budget.reserve("assessment", "m"), "failed")
    assert spend(budget) == 1
    usage = budget.usage("day")
    assert (usage.assessments, usage.requests, usage.failed) == (2, 2, 1)


def test_programs_running_at_once_cannot_share_the_last_request(make_settings, clock) -> None:
    settings = make_settings(AI_MODE="economy", AI_ASSESSMENTS_PER_DAY=7)
    open_ledger(settings).close()
    workers = 8
    together = threading.Barrier(workers)
    allowed: list[int] = []

    def program() -> None:
        ledger = open_ledger(settings)  # a connection of its own, like a second command
        together.wait()
        allowed.append(spend(AiBudget(ledger, settings, clock)))
        ledger.close()

    threads = [threading.Thread(target=program) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(allowed) == workers, "no program failed on a locked database"
    assert sum(allowed) == 7


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # Midnight in Warsaw is 23:00 UTC in winter and 22:00 UTC in summer.
        ("2026-12-23T22:59:59+00:00", "2026-12-23T23:00:00+00:00"),
        ("2026-07-10T21:59:59+00:00", "2026-07-10T22:00:00+00:00"),
        # The nights when the clocks change: 23 and 25 hours long.
        ("2026-03-29T21:59:59+00:00", "2026-03-29T22:00:00+00:00"),
        ("2026-10-25T22:59:59+00:00", "2026-10-25T23:00:00+00:00"),
    ],
)
def test_the_day_ends_at_midnight_in_warsaw(make_budget, clock, before, after) -> None:
    budget = make_budget()
    clock.now = datetime.fromisoformat(before)
    assert spend(budget) == 10
    assert spend(budget) == 0
    clock.now = datetime.fromisoformat(after)
    assert spend(budget) == 10


def test_clock_change_does_not_split_a_day(make_budget, clock) -> None:
    """02:30 happens twice on 25 October. Both belong to the same day."""
    budget = make_budget()
    clock.now = datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    assert spend(budget) == 10
    clock.now = datetime(2026, 10, 25, 1, 30, tzinfo=UTC)
    assert spend(budget) == 0


def test_the_month_ends_in_warsaw_too(make_budget, clock) -> None:
    budget = make_budget(AI_ASSESSMENTS_PER_DAY=5, AI_ASSESSMENTS_PER_MONTH=5)
    clock.now = datetime(2026, 12, 31, 22, 59, tzinfo=UTC)
    assert spend(budget) == 5
    clock.now = datetime(2026, 12, 31, 23, 0, tzinfo=UTC)
    assert spend(budget) == 5


def test_another_timezone(make_budget, clock) -> None:
    budget = make_budget(AI_BUDGET_TIMEZONE="Asia/Tokyo")
    clock.now = datetime(2026, 12, 23, 14, 59, tzinfo=UTC)
    assert spend(budget) == 10
    clock.now = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)
    assert spend(budget) == 10


def test_a_clock_set_back_does_not_give_new_requests(make_budget, clock) -> None:
    budget = make_budget()
    assert spend(budget) == 10
    clock.now -= timedelta(days=3)
    assert spend(budget) == 0


def one_call(budget: AiBudget, *attempts: Attempt) -> None:
    budget.finish(budget.reserve("letter", attempts[0].model), "ok", attempts)


def test_cost_uses_the_price_of_each_model(make_budget) -> None:
    budget = make_budget(AI_PRICES="big:4/20,small:1/5/0.1/1.25")
    million = 1_000_000
    one_call(budget, Attempt("big", Tokens(million, million)), Attempt("small", Tokens(million, 0)))
    one_call(budget, Attempt("small", Tokens(0, 0, cache_read=million, cache_write=million)))
    usage = budget.usage("day")
    assert usage.cost_usd == pytest.approx(4 + 20 + 1 + 0.1 + 1.25)
    assert (usage.requests, usage.letters, usage.without_cost) == (3, 2, 0)


def test_unknown_prices_are_said_not_guessed(make_budget) -> None:
    text = Texts("en")
    budget = make_budget()
    assert "Estimated cost: $0\n" in budget.report(text), "nothing was used yet"
    one_call(budget, Attempt("big", Tokens(1000, 10)))
    assert "no prices set" in budget.report(text)
    # Cached tokens have their own price, and "big:4/20" does not give it.
    budget = make_budget(AI_PRICES="big:4/20")
    one_call(budget, Attempt("big", Tokens(1000, 100, cache_read=5)))
    one_call(budget, Attempt("big", Tokens(1000, 100)))
    assert "$0.0060 (+ 2 calls of unknown cost)" in budget.report(text)


def test_report(make_budget) -> None:
    budget = make_budget(AI_LETTERS_PER_DAY=1, ANTHROPIC_API_KEY="sk-ant-secret")
    one_call(budget, Attempt("m", Tokens(12_345, 678)))
    budget.reserve("assessment", "m")
    budget.set_problem("could not reach Claude")
    report = budget.report(Texts("en"))
    assert "AI mode: economy" in report
    assert "Listings read: today 1/10 (9 left), this month 1/200 (199 left)" in report
    assert "Letters: today 1/1 (0 left)" in report
    assert "Tokens: 12 345 in, 678 out" in report
    assert "estimate, not a bill" in report
    assert "Fallback mode: ON" in report
    assert "letters: the daily AI limit is reached" in report
    assert "could not reach Claude" in report
    assert "sk-ant" not in report
    assert "Yedek mod: AÇIK" in budget.report(Texts("tr"))


def test_report_without_problems(make_budget) -> None:
    budget = make_budget()
    budget.set_problem("down")
    budget.set_problem("")
    assert "Fallback mode: off" in budget.report(Texts("en"))
    free = make_budget(AI_MODE="free").report(Texts("en"))
    assert "No paid requests" in free
    assert "Fallback" not in free, "rules are the normal way of working in free mode"


def test_reading_the_report_changes_nothing(make_settings, clock) -> None:
    settings = make_settings(AI_MODE="economy")
    ledger = open_ledger(settings)
    budget = AiBudget(ledger, settings, clock)
    spend(budget, most=3)

    def content() -> list[str]:
        db = sqlite3.connect(settings.database)
        try:
            return list(db.iterdump())
        finally:
            db.close()

    before = content()
    budget.report(Texts("en"))
    assert content() == before
    ledger.close()


def test_free_mode_leaves_no_file(make_settings) -> None:
    settings = make_settings()
    open_ledger(settings).close()
    assert not settings.database.exists()
