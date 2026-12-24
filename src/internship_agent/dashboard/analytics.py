"""The analytics page: how applications go, with which companies and positions, and over time.

Only counts what was recorded. An answer counts once the student has said what it means, so a guess
of the program never improves a rate. Below ten cases there is no percentage, only the numbers.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from datetime import date, datetime, timedelta
from statistics import median
from typing import get_args

from ..budget import AiBudget
from ..identity import company_key
from ..settings import Settings
from ..store import Operation
from ..text import normalize
from . import schemas
from .positions import position_of
from .queries import CourseRow, ReadOnlyStore
from .views import cost_of, first_whole_day, local_day

_FEWEST_FOR_PERCENT = 10
_PATIENCE_DAYS = 14
_PERIODS = 12  # weeks and months


def analytics_view(
    store: ReadOnlyStore, budget: AiBudget, settings: Settings, now: datetime
) -> schemas.Analytics:
    rows = store.courses()
    timezone = settings.budget_timezone

    def day_of(stored: str) -> date:
        return local_day(stored, timezone)

    today = now.astimezone(timezone).date()
    first_day = first_whole_day(store, timezone)
    has_gap = store.history_since() is not None
    times = {
        "found": Counter(map(day_of, store.first_times("found"))),
        "suggested": Counter(map(day_of, store.first_times("offered"))),
        "applied": Counter(day_of(row.applied_at) for row in rows if row.applied_at),
        "answered": Counter(
            day_of(row.answered_at) for row in rows if _is_answered(row) and row.answered_at
        ),
    }

    def periods(start_of: Callable[[date], date]) -> list[schemas.PeriodNumbers]:
        spans = _spans(start_of, first_day, today, has_gap)
        return [_period(times, budget, first, last) for first, last in spans]

    return schemas.Analytics(
        first_day=first_day,
        course=_course(rows),
        answers=_answers(rows, day_of, today),
        companies=_companies(rows),
        without_company=sum(not row.company.strip() for row in rows),
        positions=[
            schemas.PositionNumbers(name=position, **_numbers(group))
            for position, group in _grouped(rows, lambda row: position_of(row.title))
        ],
        sources=[
            schemas.GroupNumbers(name=source, **_numbers(group))
            for source, group in _grouped(rows, lambda row: row.source)
        ],
        weeks=periods(lambda day: day - timedelta(days=day.weekday())),
        months=periods(lambda day: day.replace(day=1)),
        ai=_ai(budget, settings, sum(row.applied_at is not None for row in rows)),
    )


def _is_answered(row: CourseRow) -> bool:
    return row.applied_at is not None and row.stage is not None


def _had_interview(row: CourseRow) -> bool:
    return _is_answered(row) and (row.stage == "interview" or row.had_interview)


def _course(rows: Sequence[CourseRow]) -> list[schemas.Reached]:
    """Each step as a part of the one that makes sense for it, and not of the one before: how many
    applications led to a job offer says more than how many interviews did."""
    steps: tuple[tuple[schemas.CourseStep, schemas.CourseStep | None, int], ...] = (
        ("found", None, len(rows)),
        ("suggested", "found", sum(row.is_suggested for row in rows)),
        ("letter", "suggested", sum(row.has_letter for row in rows)),
        ("applied", "suggested", sum(row.applied_at is not None for row in rows)),
        ("answered", "applied", sum(map(_is_answered, rows))),
        ("interview", "applied", sum(map(_had_interview, rows))),
        ("job_offer", "applied", sum(row.stage == "job_offer" for row in rows)),
    )
    counts = {step: count for step, _, count in steps}
    return [
        schemas.Reached(
            step=step,
            count=count,
            base=base,
            base_count=counts[base] if base else None,
            percent=_percent(count, counts[base]) if base else None,
        )
        for step, base, count in steps
    ]


def _percent(count: int, total: int) -> int | None:
    return round(100 * count / total) if total >= _FEWEST_FOR_PERCENT else None


def _answers(
    rows: Iterable[CourseRow], day_of: Callable[[str], date], today: date
) -> schemas.Answers:
    needed: list[int] = []
    waiting = 0
    to_read = 0
    overdue: list[schemas.Unanswered] = []
    for row in rows:
        if row.applied_at is None:
            continue
        applied = day_of(row.applied_at)
        to_read += row.has_open_reply
        if _is_answered(row):
            if row.answered_at:
                # An application on a website may be recorded after its answer.
                needed.append(max(0, (day_of(row.answered_at) - applied).days))
        elif not row.has_open_reply:
            days = (today - applied).days
            if days <= _PATIENCE_DAYS:
                waiting += 1
            else:
                overdue.append(
                    schemas.Unanswered(
                        job_id=row.id, title=row.title, company=row.company, days=days
                    )
                )
    return schemas.Answers(
        median_days=median(needed) if needed else None,
        fastest_days=min(needed, default=None),
        slowest_days=max(needed, default=None),
        to_read=to_read,
        waiting=waiting,
        patience_days=_PATIENCE_DAYS,
        overdue=sorted(overdue, key=lambda one: (-one.days, one.job_id)),
    )


def _companies(rows: Iterable[CourseRow]) -> list[schemas.GroupNumbers]:
    """Spelled as in most of the listings."""
    named = [row for row in rows if row.company.strip()]
    groups = _grouped(named, lambda row: company_key(row.company) or normalize(row.company))
    return [
        schemas.GroupNumbers(
            name=Counter(row.company.strip() for row in group).most_common(1)[0][0],
            **_numbers(group),
        )
        for _, group in groups
    ]


def _grouped[Key: str](
    rows: Iterable[CourseRow], key: Callable[[CourseRow], Key]
) -> list[tuple[Key, list[CourseRow]]]:
    """Where most applications went comes first, and then what fits best."""
    groups: dict[Key, list[CourseRow]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)

    def weight(item: tuple[Key, list[CourseRow]]) -> tuple[int, int, int, str]:
        name, group = item
        numbers = _numbers(group)
        return -numbers["applied"], -numbers["suggested"], -numbers["listings"], name

    return sorted(groups.items(), key=weight)


def _numbers(group: Sequence[CourseRow]) -> dict[str, int]:
    return {
        "listings": len(group),
        "suggested": sum(row.is_suggested for row in group),
        "applied": sum(row.applied_at is not None for row in group),
        "answered": sum(map(_is_answered, group)),
        "interviews": sum(map(_had_interview, group)),
    }


def _spans(
    start_of: Callable[[date], date], first_day: date | None, today: date, has_gap: bool
) -> list[tuple[date, date]]:
    """The first and last day of the newest weeks or months, the oldest first.

    `has_gap`: the program ran before `first_day` without recording it, so the week in which the
    recording began would look too quiet.
    """
    if first_day is None:
        return []
    earliest = first_day if has_gap else start_of(first_day)
    spans: list[tuple[date, date]] = []
    last = today
    while len(spans) < _PERIODS and (start := start_of(last)) >= earliest:
        spans.append((start, last))
        last = start - timedelta(days=1)
    return spans[::-1]


def _period(
    times: dict[str, Counter[date]], budget: AiBudget, first: date, last: date
) -> schemas.PeriodNumbers:
    counts = {
        name: sum(count for day, count in days.items() if first <= day <= last)
        for name, days in times.items()
    }
    used = budget.usage_between(first, last)
    return schemas.PeriodNumbers(
        first_day=first,
        last_day=last,
        ai_requests=used.assessments + used.letters,
        ai_cost=cost_of(used),
        **counts,
    )


def _ai(budget: AiBudget, settings: Settings, applications: int) -> schemas.AiNumbers:
    used = budget.usage_so_far()
    cost = cost_of(used)
    return schemas.AiNumbers(
        has_prices=bool(settings.prices),
        requests=used.assessments + used.letters,
        cost=cost,
        usd_per_application=cost.usd / applications if cost.usd and applications else None,
        operations=[_operation(budget, operation) for operation in get_args(Operation)],
    )


def _operation(budget: AiBudget, operation: Operation) -> schemas.OperationNumbers:
    used = budget.usage_so_far(operation)
    requests, cost = used.assessments + used.letters, cost_of(used)
    with_price = requests - used.without_cost
    return schemas.OperationNumbers(
        operation=operation,
        requests=requests,
        cost=cost,
        usd_each=used.cost_usd / with_price if with_price else None,
    )
