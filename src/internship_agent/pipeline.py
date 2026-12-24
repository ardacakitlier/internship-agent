"""One daily search: collect, read with free rules, ask the AI where it helps, pick the best.

The rules order the work: the most promising listings get the AI's limited requests first. Rules
alone may offer a listing, but never drop one for good. What they do not recommend stays undecided
until the AI reads it, the listing or the profile changes, or it is no longer listed. A low score
drops nothing either, whoever gave it: missing skills can be learned. Only a requirement that is
clearly not met does.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import httpx

from .assistant import Assistant, RuleAssistant
from .errors import (
    AssistantError,
    AssistantUnavailable,
    BudgetExhausted,
    KnownUnusable,
    explain,
)
from .filters import passes
from .models import Assessment, Decision, Job
from .profile import Profile
from .scoring import Commute, FindOffice, decide
from .sources import Source, SourceError
from .sources.career_boards import PartialResult
from .store import Store, StoredJob
from .texts import Texts

MAX_FAILURES_IN_A_ROW = 3  # then the assistant is down, not confused by one listing


@dataclass
class SearchResult:
    found: int = 0
    offers: list[StoredJob] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)
    was_read: bool = False  # at least one source answered
    undecided: int = 0  # not reported before, and the rules alone do not recommend them
    not_assessed: int = 0  # meant for the AI, but read by the rules this time
    assistant_error: str = ""  # why


def collect(sources: Sequence[Source], profile: Profile, result: SearchResult) -> list[Job]:
    """Read every source. One that fails is reported, and the others still count."""
    jobs: list[Job] = []
    for source in sources:
        try:
            jobs += source.fetch(lambda job: passes(job, profile.accept_remote))
            result.was_read = True
        except PartialResult as partial:
            jobs += partial.jobs
            result.was_read = result.was_read or bool(partial.jobs)
            result.failed_sources.append(str(partial))
        except SourceError as error:
            result.failed_sources.append(str(error))
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            result.failed_sources.append(f"{source.name} ({type(error).__name__})")
    return jobs


def search(
    sources: Sequence[Source],
    store: Store,
    profile: Profile,
    assistant: Assistant,
    commute: Commute,
    find_office: FindOffice,
    read_conflicts: bool = False,
) -> SearchResult:
    """`read_conflicts`: let the AI also check listings that the rules found a clear conflict in."""
    result = SearchResult()
    result.found = store.add_jobs(collect(sources, profile, result))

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
    for stored in store.open_jobs():
        # A listing may have waited since a day with enough offers. The answer stored with it can
        # be outdated, so only the assistant says whether it still holds. The timetable, commute
        # and minimum score may have changed in any case, so Python decides again.
        if known := assistant.recall(stored.job, profile):
            record(judge(stored, known, by_rules=False))
            continue
        if stored.decision is None or stored.decision.keep:
            not_reported.add(stored.id)
        by_rules = judge(stored, rules.assess(stored.job, profile), by_rules=True)
        assert by_rules.decision is not None
        unread.append((by_rules, by_rules.decision))
    unread.sort(key=lambda item: (item[1].has_conflict, -item[1].score))

    uses_ai = not isinstance(assistant, RuleAssistant)
    failures = 0
    for by_rules, decision in unread:
        needs_ai = uses_ai and (read_conflicts or not decision.has_conflict)
        if needs_ai and failures < MAX_FAILURES_IN_A_ROW:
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
    return result


def _best_first(stored: StoredJob) -> tuple[bool, int]:
    """Listings the AI has read come first, because the two kinds of score do not compare."""
    assert stored.decision is not None
    return stored.decision.by_rules, -stored.decision.score
