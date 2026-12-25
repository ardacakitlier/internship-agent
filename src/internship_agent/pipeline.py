"""One daily search: collect, read with free rules, ask the AI where it helps, pick the best.

The rules order the work: the most promising listings get the AI's limited requests first. Rules
alone may offer a listing, but never drop one for good. What they do not recommend stays undecided
until the AI reads it, the listing or the profile changes, or it is no longer listed. A low score
drops nothing either, whoever gave it: missing skills can be learned. Only a requirement that is
clearly not met does.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

import httpx

from .errors import (
    AssistantError,
    AssistantUnavailable,
    BudgetExhausted,
    KnownUnusable,
    explain,
)
from .filters import passes
from .models import Assessment, Decision, Job, Reading, SourceProblem
from .profile import Profile
from .rules import Assistant, RuleAssistant
from .scoring import Commute, FindOffice, decide
from .sources import JobFilter, PartialResult, Report, Source, SourceError, problem_of
from .sources.career_boards import CareerBoards
from .store import Store, StoredJob
from .texts import Texts

MAX_FAILURES_IN_A_ROW = 3  # then the assistant is down, not confused by one listing


@dataclass
class SearchResult:
    found: int = 0  # new openings
    listings: int = 0  # all that the sources showed, the known ones too
    suitable: int = 0  # openings among them that are recommended
    readings: list[Reading] = field(default_factory=list)
    number: int | None = None  # in the history of searches
    offers: list[StoredJob] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)
    undecided: int = 0  # not reported before, and the rules alone do not recommend them
    not_assessed: int = 0  # meant for the AI, but read by the rules this time
    assistant_error: str = ""  # why

    @property
    def was_read(self) -> bool:
        """At least one source answered."""
        return any(reading.problem in {None, "partial"} for reading in self.readings)


class Progress(Protocol):
    """Who wants to know how far a search is."""

    def add(self, reading: Reading) -> None: ...

    def judging(self) -> None: ...


class _Nobody:
    def add(self, reading: Reading) -> None: ...

    def judging(self) -> None: ...


def collect(
    sources: Sequence[Source],
    profile: Profile,
    result: SearchResult,
    report: Report = lambda _: None,
) -> list[Job]:
    """Read every source. One that fails is reported, and the others still count."""
    jobs: list[Job] = []

    def note(reading: Reading) -> None:
        result.readings.append(reading)
        report(reading)

    for source in sources:
        try:
            if isinstance(source, CareerBoards):  # which reports every company by itself
                jobs += source.fetch(_wanted(profile), note)
                continue
            found = source.fetch(_wanted(profile))
        except PartialResult as partial:
            jobs += partial.jobs
            result.failed_sources.append(str(partial))
            if not isinstance(source, CareerBoards):
                problem = partial.problem if partial.jobs else "unreachable"
                note(_reading(source, len(partial.jobs), problem))
        except (SourceError, httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            is_explained = isinstance(error, SourceError)
            result.failed_sources.append(
                str(error) if is_explained else f"{source.name} ({type(error).__name__})"
            )
            note(_reading(source, 0, problem_of(error)))
        else:
            jobs += found
            note(_reading(source, len(found)))
    return jobs


def _wanted(profile: Profile) -> JobFilter:
    return lambda job: passes(job, profile.accept_remote)


def _reading(source: Source, listings: int, problem: SourceProblem | None = None) -> Reading:
    return Reading(
        provider=source.name.lower(), name=source.name, listings=listings, problem=problem
    )


def _read_to_the_end(readings: Sequence[Reading]) -> set[tuple[str, str]]:
    """The company pages without a failure. Two pages can belong to one company."""
    failed = {(one.provider, one.name) for one in readings if one.problem}
    return {(one.provider, one.name) for one in readings} - failed


def search(
    sources: Sequence[Source],
    store: Store,
    profile: Profile,
    assistant: Assistant,
    commute: Commute,
    find_office: FindOffice,
    read_conflicts: bool = False,
    progress: Progress | None = None,
    keeps_ai_answers: bool = False,
) -> SearchResult:
    """`read_conflicts`: let the AI also check listings that the rules found a clear conflict in.

    `keeps_ai_answers`: the rules do not replace what the AI has said for the same profile.
    """
    progress = progress or _Nobody()
    result = SearchResult()
    jobs = collect(sources, profile, result, progress.add)
    complete = _read_to_the_end(result.readings)
    added = store.add_search_results(jobs, complete, _wanted(profile))
    result.found, result.listings = added.new, added.listings

    good: list[StoredJob] = []

    def judge(stored: StoredJob, assessment: Assessment, by_rules: bool) -> StoredJob:
        decision = decide(stored.job, assessment, profile, commute, find_office, by_rules)
        return replace(stored, assessment=assessment, decision=decision)

    def record(judged: StoredJob) -> None:
        assert judged.assessment is not None and judged.decision is not None
        store.save_evaluation(judged.id, judged.assessment, judged.decision)
        if judged.decision.keep:
            good.append(judged)
        elif judged.decision.has_conflict and not (
            judged.decision.by_rules or judged.decision.is_doubtful
        ):
            store.set_status(judged.id, "rejected", "; ".join(judged.decision.cons))

    rules = RuleAssistant()
    unread: list[tuple[StoredJob, Decision]] = []
    not_reported: set[int] = set()  # as undecided
    uses_ai = not isinstance(assistant, RuleAssistant)
    key = profile.judging_key()
    for stored in store.open_jobs():
        progress.judging()
        # A listing may have waited since a day with enough offers. The answer stored with it can
        # be outdated, so only the assistant says whether it still holds. The timetable, commute
        # and minimum score may have changed in any case, so Python decides again.
        if known := assistant.recall(stored.job, profile):
            record(judge(stored, known, by_rules=False))
            continue
        if keeps_ai_answers and (read := _read_by_ai(stored, key)):
            record(judge(stored, read, by_rules=False))
            continue
        if stored.decision is None or stored.decision.keep:
            not_reported.add(stored.id)
        by_rules = judge(stored, rules.assess(stored.job, profile), by_rules=True)
        assert by_rules.decision is not None
        unread.append((by_rules, by_rules.decision))
    unread.sort(key=lambda item: (item[1].has_conflict, -item[1].score))

    failures = 0
    for by_rules, decision in unread:
        needs_ai = uses_ai and (read_conflicts or not decision.has_conflict)
        if needs_ai and failures < MAX_FAILURES_IN_A_ROW:
            progress.judging()
            try:
                assessment = assistant.assess(by_rules.job, profile)
            except KnownUnusable:
                needs_ai = False
            except AssistantError as error:
                result.assistant_error = explain(error, Texts(profile.message_language))
                if isinstance(error, AssistantUnavailable):
                    failures = MAX_FAILURES_IN_A_ROW
                elif not isinstance(error, BudgetExhausted):
                    failures += 1
                # With no budget left, the loop goes on: answers it already has are free.
            else:
                failures = 0
                record(judge(by_rules, assessment, by_rules=False))
                continue
        result.not_assessed += needs_ai
        result.undecided += by_rules.id in not_reported and not decision.keep
        record(by_rules)

    good.sort(key=_best_first)
    result.offers = good[: profile.max_offers_per_day]
    result.suitable = store.count_recommended(added.job_ids)
    return result


def _read_by_ai(stored: StoredJob, profile_key: str) -> Assessment | None:
    """What the AI said about it before, for the same profile. Keywords do not know better."""
    decision = stored.decision
    if decision is None or decision.by_rules or decision.profile_key != profile_key:
        return None
    return stored.assessment


def _best_first(stored: StoredJob) -> tuple[bool, int]:
    """Listings the AI has read come first, because the two kinds of score do not compare."""
    assert stored.decision is not None
    return stored.decision.by_rules, -stored.decision.score
