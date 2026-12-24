"""Keeps AI use within the student's own limits, and reports what was used.

Every request is counted in SQLite before it is sent. A restart, a repeated search or a second
command running at the same time therefore cannot get around a limit.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import get_args

from .errors import AiProblem, BudgetExhausted, Period
from .settings import CallLimits, Settings
from .store import AiUsage, CallStatus, Operation, SavedAnswer, Store, Tokens
from .texts import Texts

_PROBLEM = "ai_problem"
_PROBLEM_KIND = "ai_problem_kind"


@dataclass(frozen=True)
class Attempt:
    """One run of one model. A request has two when a fallback model had to answer."""

    model: str
    tokens: Tokens


@dataclass(frozen=True)
class Fallback:
    """Which work the rules do at the moment instead of the AI, and why."""

    assessments: Period | None  # the limit that is used up
    letters: Period | None
    problem: str | None  # why the last request failed
    problem_kind: AiProblem | None

    @property
    def is_on(self) -> bool:
        return bool(self.assessments or self.letters or self.problem)


def open_ledger(settings: Settings) -> Store:
    """The database that counts AI requests, also for commands that keep their jobs in memory."""
    if not settings.use_claude and not settings.database.exists():
        return Store(":memory:")  # Nothing to count, so `preview` leaves no file behind.
    settings.private.mkdir(parents=True, exist_ok=True)
    return Store(settings.database)


def _stamp(moment: datetime) -> str:
    """Always UTC and always the same length, so that text order is time order."""
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


class AiBudget:
    def __init__(
        self,
        store: Store,
        settings: Settings,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._settings = settings
        self._clock = clock

    def _start_of(self, period: Period) -> str:
        """Midnight where the student lives, on a day that may have 23 or 25 hours."""
        now = self._clock().astimezone(self._settings.budget_timezone)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
        return _stamp(midnight if period == "day" else midnight.replace(day=1))

    def _limits(self, operation: Operation) -> CallLimits:
        is_assessment = operation == "assessment"
        return self._settings.assess_limits if is_assessment else self._settings.letter_limits

    def usage(self, period: Period) -> AiUsage:
        return self._store.ai_usage(self._start_of(period))

    def daily_usage(self, days: int) -> list[tuple[date, AiUsage]]:
        """One entry per day where the student lives, the last one being today."""
        today = self._clock().astimezone(self._settings.budget_timezone).date()
        window = [today - timedelta(days=ago) for ago in reversed(range(days))]
        return [(day, self.usage_between(day, day)) for day in window]

    def usage_so_far(self, operation: Operation | None = None) -> AiUsage:
        """Since the first request that was recorded, of one kind or of all."""
        return self._store.ai_usage(operation=operation)

    def usage_between(self, first: date, last: date) -> AiUsage:
        """From midnight to midnight where the student lives. Both days count."""

        def midnight(day: date) -> str:
            return _stamp(datetime.combine(day, time(), self._settings.budget_timezone))

        return self._store.ai_usage(midnight(first), midnight(last + timedelta(days=1)))

    def fallback(self) -> Fallback | None:
        """None in free mode, where the rules are not a fallback."""
        if not self._settings.use_claude:
            return None
        problem = self._store.get_meta(_PROBLEM)
        kind = self._store.get_meta(_PROBLEM_KIND)
        kinds: tuple[AiProblem, ...] = get_args(AiProblem)
        known: AiProblem = next((one for one in kinds if one == kind), "other")
        return Fallback(
            assessments=self._spent_period("assessment"),
            letters=self._spent_period("letter"),
            problem=problem,
            problem_kind=known if problem else None,
        )

    def reserve(self, operation: Operation, model: str) -> int:
        """Take one call from the budget. Must come before the request, and pays for one only."""
        since = (self._start_of("day"), self._start_of("month"))
        limits = self._limits(operation)
        call = self._store.reserve_ai_call(operation, model, _stamp(self._clock()), since, limits)
        if call is None:
            raise BudgetExhausted(self._spent_period(operation) or "day")
        return call

    def _spent_period(self, operation: Operation) -> Period | None:
        limits = self._limits(operation)

        def used(period: Period) -> int:
            usage = self.usage(period)
            return usage.assessments if operation == "assessment" else usage.letters

        # The month first, because a new day does not help then.
        if used("month") >= limits.per_month:
            return "month"
        return "day" if used("day") >= limits.per_day else None

    def finish(self, call: int, status: CallStatus, attempts: Sequence[Attempt] = ()) -> None:
        tokens = Tokens(
            input=sum(a.tokens.input for a in attempts),
            output=sum(a.tokens.output for a in attempts),
            cache_read=sum(a.tokens.cache_read for a in attempts),
            cache_write=sum(a.tokens.cache_write for a in attempts),
        )
        requests = 0 if status == "unsent" else max(1, len(attempts))
        self._store.finish_ai_call(
            call, status, requests, tokens if attempts else None, self._cost(attempts)
        )

    def _cost(self, attempts: Sequence[Attempt]) -> float | None:
        """An estimate from the prices in .env; None when a price is missing."""
        costs = [self._attempt_cost(attempt) for attempt in attempts]
        known = [cost for cost in costs if cost is not None]
        return sum(known) if costs and len(known) == len(costs) else None

    def _attempt_cost(self, attempt: Attempt) -> float | None:
        price, tokens = self._settings.prices.get(attempt.model), attempt.tokens
        if price is None:
            return None
        parts = (
            (tokens.input, price.input),
            (tokens.output, price.output),
            (tokens.cache_read, price.cache_read),
            (tokens.cache_write, price.cache_write),
        )
        total = 0.0
        for count, per_million in parts:
            if count and per_million is None:
                return None
            total += count * (per_million or 0) / 1_000_000
        return total

    def set_problem(self, message: str, kind: AiProblem = "other") -> None:
        """Remember why the last request failed, so that `usage` can show it. '' when it worked."""
        if message:
            self._store.set_meta(_PROBLEM, message)
            self._store.set_meta(_PROBLEM_KIND, kind)
        else:
            self._store.delete_meta(_PROBLEM)
            self._store.delete_meta(_PROBLEM_KIND)

    def saved_answer(self, key: str, operation: Operation, model: str) -> SavedAnswer | None:
        saved = self._store.saved_answer(key)
        if saved and saved.json is not None:
            self._store.add_cache_hit(operation, model, _stamp(self._clock()))
        return saved

    def save_answer(self, key: str, answer: str | None) -> None:
        self._store.save_answer(key, answer)

    def report(self, text: Texts) -> str:
        """What /usage and `internship-agent usage` show. Only reads, and never shows a key."""
        settings = self._settings
        day, month = self.usage("day"), self.usage("month")
        lines = [text("usage_mode", mode=settings.ai_mode)]
        if settings.use_claude:
            for title, used, limits in (
                ("usage_assessments", (day.assessments, month.assessments), settings.assess_limits),
                ("usage_letters", (day.letters, month.letters), settings.letter_limits),
            ):
                lines.append(
                    text(
                        title,
                        day=used[0],
                        day_limit=limits.per_day,
                        day_left=max(0, limits.per_day - used[0]),
                        month=used[1],
                        month_limit=limits.per_month,
                        month_left=max(0, limits.per_month - used[1]),
                    )
                )
        else:
            lines.append(text("usage_free"))
        lines += [
            text("usage_period", period=text("today"), **self._numbers(day, text)),
            text("usage_period", period=text("this_month"), **self._numbers(month, text)),
            text("usage_estimate"),
            self._fallback_line(text),
        ]
        return "\n".join(line for line in lines if line)

    def _numbers(self, usage: AiUsage, text: Texts) -> dict[str, object]:
        def grouped(number: int) -> str:
            return f"{number:,}".replace(",", " ")

        if not usage.requests:
            cost = "$0"
        elif not self._settings.prices:
            cost = text("cost_no_prices")
        else:
            cost = f"${usage.cost_usd:.4f}"
            if usage.without_cost:
                cost += " " + text("cost_partial", count=usage.without_cost)
        return {
            "requests": usage.requests,
            "failed": usage.failed,
            "cache_hits": usage.cache_hits,
            "input": grouped(
                usage.tokens.input + usage.tokens.cache_read + usage.tokens.cache_write
            ),
            "output": grouped(usage.tokens.output),
            "cost": cost,
        }

    def _fallback_line(self, text: Texts) -> str:
        fallback = self.fallback()
        if fallback is None:
            return ""
        spent = {"for_assessments": fallback.assessments, "for_letters": fallback.letters}
        reasons = [
            f"{text(name)}: {text(f'budget_{period}')}" for name, period in spent.items() if period
        ]
        if fallback.problem:
            reasons.append(text("last_request_failed", error=fallback.problem))
        return text("fallback_on", reasons="; ".join(reasons)) if reasons else text("fallback_off")
