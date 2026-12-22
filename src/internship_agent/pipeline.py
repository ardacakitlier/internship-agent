"""One daily search: collect, drop what cannot fit, assess the rest, pick the best."""

from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx

from .assistant import Assistant, AssistantError
from .filters import passes
from .models import Job
from .profile import Profile
from .scoring import Commute, FindOffice, decide
from .sources import Source, SourceError
from .sources.career_boards import PartialResult
from .store import Store, StoredJob

MAX_ASSESSMENTS = 60  # per search, so one odd day cannot run up the AI bill
MAX_FAILURES_IN_A_ROW = 3  # then the assistant is down, not confused by one listing


@dataclass
class SearchResult:
    found: int = 0
    offers: list[StoredJob] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)
    not_assessed: int = 0
    assistant_error: str = ""


def collect(sources: Sequence[Source], profile: Profile) -> tuple[list[Job], list[str]]:
    """Read every source. One that fails is reported, and the others still count."""
    jobs: list[Job] = []
    failed: list[str] = []
    for source in sources:
        try:
            jobs += source.fetch(lambda job: passes(job, profile.accept_remote))
        except PartialResult as partial:
            jobs += partial.jobs
            failed.append(str(partial))
        except SourceError as error:
            failed.append(str(error))
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            failed.append(f"{source.name} ({type(error).__name__})")
    return jobs, failed


def search(
    sources: Sequence[Source],
    store: Store,
    profile: Profile,
    assistant: Assistant,
    commute: Commute,
    find_office: FindOffice,
) -> SearchResult:
    result = SearchResult()
    jobs, result.failed_sources = collect(sources, profile)
    result.found = sum(store.add_job(job) for job in jobs)

    # Also picks up jobs left over from an earlier search that was interrupted.
    good: list[StoredJob] = []
    assessed = failures = 0
    for stored in store.jobs("new"):
        if stored.decision and stored.decision.keep:
            good.append(stored)  # Was good enough before, but over that day's limit.
            continue
        if assessed >= MAX_ASSESSMENTS:
            continue
        if failures >= MAX_FAILURES_IN_A_ROW:
            result.not_assessed += 1
            continue
        assessed += 1
        try:
            assessment = assistant.assess(stored.job, profile)
        except AssistantError as error:
            result.not_assessed += 1
            result.assistant_error = str(error)
            failures += 1
            continue
        failures = 0
        decision = decide(stored.job, assessment, profile, commute, find_office)
        store.save_evaluation(stored.id, assessment, decision)
        if not decision.keep:
            store.set_status(stored.id, "rejected", "; ".join(decision.cons))
        elif updated := store.job(stored.id):
            good.append(updated)

    good.sort(key=lambda s: s.decision.score if s.decision else 0, reverse=True)
    result.offers = good[: profile.max_offers_per_day]
    return result
