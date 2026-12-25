"""Where listings come from: official APIs, pages that companies publish for search engines, or the
student's own inbox. A source is only ever read. Nothing in this package can apply or send."""

from collections.abc import Callable, Sequence
from typing import Protocol

import httpx

from ..models import Job, Reading, SourceProblem

JobFilter = Callable[[Job], bool]
Report = Callable[[Reading], None]


class Source(Protocol):
    name: str

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        """Listings that pass the filter. Raises when the source cannot be read."""
        ...


class SourceError(Exception):
    """A source could not be read. The message is safe to show: it holds no keys."""

    def __init__(self, message: str, problem: SourceProblem = "unreachable") -> None:
        super().__init__(message)
        self.problem = problem


class PartialResult(SourceError):
    """Some of it could not be read, but these jobs are fine."""

    def __init__(self, jobs: list[Job], failed: list[str]) -> None:
        super().__init__(", ".join(failed), "partial")
        self.jobs = jobs


def problem_of(error: Exception) -> SourceProblem:
    if isinstance(error, SourceError):
        return error.problem
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        if status in {401, 403, 429}:
            return "refused"
        return "missing" if status in {404, 410} else "unreachable"
    return "unreachable" if isinstance(error, httpx.HTTPError) else "changed"
