"""Where listings come from. Every source is an official API or the student's own inbox."""

from collections.abc import Callable, Sequence
from typing import Protocol

from ..models import Job

JobFilter = Callable[[Job], bool]


class Source(Protocol):
    name: str

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        """Listings that pass the filter. Raises when the source cannot be read."""
        ...


class SourceError(Exception):
    """A source could not be read. The message is safe to show: it holds no keys."""
