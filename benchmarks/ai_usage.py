"""How many AI requests a made-up month needs, before and after the usage limits.

    python benchmarks/ai_usage.py

Everything is synthetic: the student, the listings and the AI's answers. Nothing is sent, so the
numbers compare the program's behaviour. They are not measured savings and not a bill.

- "before" follows the program as it was at commit 9d2b14d (see `Before`), without limits by day
  and without memory.
- The other rows run the real `search`, `ClaudeAssistant` and `AiBudget` with a pretend client.
"""

import json
import random
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2

from internship_agent.assistant import ClaudeAssistant
from internship_agent.budget import AiBudget
from internship_agent.demo import DEMO_PROFILE
from internship_agent.errors import AssistantError
from internship_agent.models import Assessment, Job, LanguageNeed, Letter
from internship_agent.pipeline import MAX_FAILURES_IN_A_ROW, search
from internship_agent.rules import Assistant, RuleAssistant
from internship_agent.settings import AiMode, default_limits, load_settings
from internship_agent.store import Store

DAYS = 30
LISTED_FOR = 20  # days until a listing disappears
OUTAGE_DAY = 12  # Claude cannot be reached all day
PROFILE = DEMO_PROFILE.model_copy(update={"max_offers_per_day": 20})
FILLER = "We build tools that people use every day, and we work in small teams. " * 5
NOTICE = "We are an equal opportunity employer and do not discriminate on the basis of race. " * 4

# Kind: (share, text, what a careful reader finds: skill match and required Polish)
KINDS: dict[str, tuple[int, str, int, bool]] = {
    "clear match": (30, "Backend work in Python and SQL.", 85, False),
    "match in other words": (15, "Write services with the platform team.", 75, False),
    "other field": (25, "Support the events and communications team.", 20, False),
    "needs Polish": (20, "Backend work in Python and SQL. Fluent Polish required.", 85, True),
    "only sounds right": (10, "Sell our Python and SQL backend courses.", 25, False),
}
SUITABLE = {"clear match", "match in other words"}


@dataclass(frozen=True)
class Month:
    name: str
    new_per_day: int
    searches_per_day: int
    previews: frozenset[int]  # days on which the student runs `preview`
    previews_each: int


MONTHS = (
    Month("quiet month", 3, 1, frozenset(), 0),
    Month("ordinary month", 3, 2, frozenset({0, 1, 2, 9, 16, 23}), 2),
    Month("heavy month", 15, 3, frozenset(range(DAYS)), 1),
)


@dataclass
class Result:
    requests: Counter[str] = field(default_factory=Counter)
    offered: int = 0
    kept: int = 0
    dropped: int = 0


def make_listings(month: Month) -> list[list[Job]]:
    """The new listings of every day. The seed makes every run the same."""
    chance = random.Random(2026)
    kinds = list(KINDS)
    shares = [KINDS[kind][0] for kind in kinds]
    return [
        [
            Job(
                source="greenhouse",
                provider_id=f"greenhouse:{day}-{n}",
                title=f"Intern {day}-{n}",
                company="Made-up Company",
                location="Warszawa",
                url=f"https://example.com/{day}/{n}",
                team=(kind := chance.choices(kinds, shares)[0]),
                description=f"{KINDS[kind][1]}\n{FILLER}\n{NOTICE}",
            )
            for n in range(month.new_per_day)
        ]
        for day in range(DAYS)
    ]


def listed(listings: list[list[Job]], day: int) -> list[Job]:
    return [job for new in listings[max(0, day - LISTED_FOR) : day + 1] for job in new]


def facts(kind: str) -> Assessment:
    _, _, skill_match, needs_polish = KINDS[kind]
    return Assessment(
        is_internship=True,
        skill_match=skill_match,
        listing_language="en",
        required_languages=[LanguageNeed(code="pl", level="C1")] if needs_polish else [],
        weekly_hours=None,
        runs_during_term=None,
        office_address=None,
        reasons_for=[],
        reasons_against=[],
    )


class Before:
    """The program at commit 9d2b14d: every listing without a decision, at most 60 per search.

    `preview` started from nothing each time, every press on Apply bought a new letter, and the
    library sent a failed request three times.
    """

    MOST_PER_SEARCH, TRIES = 60, 3

    def __init__(self) -> None:
        self.result = Result()
        self._decided: set[str] = set()

    def _read(self, jobs: list[Job], decided: set[str], is_outage: bool) -> None:
        unread = [job for job in jobs if job.url not in decided][: self.MOST_PER_SEARCH]
        if is_outage:
            self.result.requests["assessment"] += (
                min(len(unread), MAX_FAILURES_IN_A_ROW) * self.TRIES
            )
            return
        self.result.requests["assessment"] += len(unread)
        for job in unread:
            decided.add(job.url)
            self.result.offered += decided is self._decided and job.team in SUITABLE

    def run(self, month: Month, listings: list[list[Job]]) -> Result:
        for day in range(DAYS):
            jobs, is_outage = listed(listings, day), day == OUTAGE_DAY
            for _ in range(month.previews_each if day in month.previews else 0):
                self._read(jobs, set(), is_outage)
            for _ in range(month.searches_per_day):
                self._read(jobs, self._decided, is_outage)
            for _ in student_actions(day):
                self.result.requests["letter"] += self.TRIES if is_outage else 1
        suitable = {j.url for new in listings for j in new if j.team in SUITABLE}
        self.result.kept = len(suitable - self._decided)
        return self.result


def student_actions(day: int) -> Iterator[str]:
    """One application on every working day, sometimes pressed twice, often with one change."""
    if day % 7 < 5:
        yield "apply"
        if day % 3 == 0:
            yield "apply"
        if day % 2 == 0:
            yield "change"


class PretendClient:
    """Stands in for the library's client. It has no network code at all."""

    def __init__(self, result: Result, kinds: dict[str, str]) -> None:
        self._result, self._kinds = result, kinds
        self.is_outage = False
        self.messages = SimpleNamespace(create=self._create)
        self.beta = SimpleNamespace(messages=self.messages)

    def with_options(self, **_: object) -> "PretendClient":
        return self

    def _create(self, **request: Any) -> SimpleNamespace:
        task = request["messages"][0]["content"]
        is_assessment = "skill_match" in json.dumps(request["output_config"])
        self._result.requests["assessment" if is_assessment else "letter"] += 1
        if self.is_outage:
            raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://invalid"))
        title = task.split("Title: ", 1)[1].split("\n", 1)[0]
        letter = Letter(subject="Internship", body=f"Letter for {title}, {len(task)}")
        answer = facts(self._kinds[title]) if is_assessment else letter
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=answer.model_dump_json())],
            usage=SimpleNamespace(
                input_tokens=0,
                output_tokens=0,
                cache_read_input_tokens=0,
                cache_creation_input_tokens=0,
            ),
        )


class NoCommute:
    def minutes_to(self, target: object) -> None:
        return None


class Listings:
    name = "made up"

    def __init__(self, jobs: list[Job]) -> None:
        self._jobs = jobs

    def fetch(self, wanted: object) -> list[Job]:
        return self._jobs


def run_mode(mode: AiMode, month: Month, listings: list[list[Job]]) -> Result:
    result = Result()
    kinds = {job.title: job.team for new in listings for job in new}
    client = PretendClient(result, kinds)
    settings = replace(load_settings(Path(__file__).parent), **limits_of(mode))
    now = [datetime(2026, 11, 1, 7, tzinfo=UTC)]
    budget = AiBudget(Store(":memory:"), settings, lambda: now[0])
    store = Store(":memory:")
    assistant: Assistant = RuleAssistant()
    if mode != "free":
        assistant = ClaudeAssistant(
            lambda: client,  # type: ignore[arg-type, return-value]
            settings.assess_model,
            settings.letter_model,
            budget,
        )

    def look(jobs: list[Job], into: Store) -> list[Any]:
        found = search(
            [Listings(jobs)], into, PROFILE, assistant, NoCommute(), lambda _: None,
            read_conflicts=mode == "quality",
        )  # fmt: skip
        return found.offers

    for day in range(DAYS):
        jobs, client.is_outage = listed(listings, day), day == OUTAGE_DAY
        for _ in range(month.previews_each if day in month.previews else 0):
            look(jobs, Store(":memory:"))
        for _ in range(month.searches_per_day):
            for offer in look(jobs, store):
                store.set_status(offer.id, "offered")
        letter: Letter | None = None
        for action in student_actions(day):
            try:
                previous = letter if action == "change" else None
                letter = assistant.write_letter(
                    listings[day][0], PROFILE, "en", previous, "shorter" if previous else ""
                )
            except AssistantError:
                pass  # The bot shows the template, or the unchanged letter.
        now[0] += timedelta(days=1)

    result.offered = sum(j.job.team in SUITABLE for j in store.jobs("offered"))
    result.kept = sum(j.job.team in SUITABLE for j in store.jobs("new"))
    result.dropped = sum(j.job.team in SUITABLE for j in store.jobs("rejected"))
    return result


def limits_of(mode: AiMode) -> dict[str, Any]:
    """The defaults, whatever is set on this computer."""
    assessments, letters = default_limits(mode)
    return {"ai_mode": mode, "assess_limits": assessments, "letter_limits": letters}


def main() -> None:
    print(__doc__.splitlines()[0])
    for month in MONTHS:
        listings = make_listings(month)
        suitable = sum(job.team in SUITABLE for new in listings for job in new)
        total = sum(map(len, listings))
        # Without previews, "before" already asked about most listings only once.
        print(
            f"\n{month.name}: {total} listings ({suitable} suitable), "
            f"{month.searches_per_day} search(es) a day, "
            f"{len(month.previews) * month.previews_each} previews, one day without Claude"
        )
        header = ("", "read", "letters", "requests", "change", "offered", "undecided", "dropped")
        print("{:<9}{:>7}{:>9}{:>10}{:>8}{:>9}{:>11}{:>9}".format(*header))
        rows = {"before": Before().run(month, listings)}
        modes: tuple[AiMode, ...] = ("free", "economy", "quality")
        rows |= {mode: run_mode(mode, month, listings) for mode in modes}
        base = rows["before"].requests.total()
        for name, row in rows.items():
            used = row.requests.total()
            print(
                f"{name:<9}{row.requests['assessment']:>7}{row.requests['letter']:>9}{used:>10}"
                f"{(used - base) / base:>8.0%}{row.offered:>9}{row.kept:>11}{row.dropped:>9}"
            )
    print("\noffered, undecided, dropped: what happened to the suitable listings")


if __name__ == "__main__":
    main()
