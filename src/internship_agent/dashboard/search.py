"""The button 'Search now'. It starts the free search of `discovery.py` and shows how far it is.

This is the only thing that the dashboard can start. A search reads public pages and writes what it
finds into the local database. It uses the fixed rules in every AI mode, so it never costs anything,
and nothing here can apply, send an email or write to Telegram.
"""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import closing
from datetime import datetime, timedelta

import httpx

from ..discovery import Discovery, build_sources, expected_sources
from ..models import SearchProgress
from ..profile import Profile
from ..settings import Settings
from ..store import Store
from ..web import reading_client
from . import schemas
from .queries import ReadOnlyStore, SearchRow
from .views import as_time

log = logging.getLogger(__name__)

# Listings change a few times a day. Asking 52 companies again and again would help nobody.
PAUSE = timedelta(minutes=15)
_HISTORY = 20


class SearchRunning(Exception):
    pass


class Searches:
    """Starts searches in the background, one at a time."""

    def __init__(
        self, settings: Settings, make_client: Callable[[], httpx.Client] = reading_client
    ) -> None:
        self._settings = settings
        self._make_client = make_client
        self._thread: threading.Thread | None = None

    def start(self, profile: Profile) -> None:
        """Returns as soon as the search has begun. Raises when another one is running."""
        has_begun: Future[bool] = Future()
        self._thread = threading.Thread(
            target=self._search, args=(profile, has_begun), name="search", daemon=True
        )
        self._thread.start()
        if not has_begun.result():
            raise SearchRunning

    def wait(self) -> None:
        if self._thread:
            self._thread.join()

    def _search(self, profile: Profile, has_begun: Future[bool]) -> None:
        # A connection to SQLite belongs to one thread, so this one opens its own.
        try:
            with self._make_client() as client, closing(Store(self._settings.database)) as store:
                sources = build_sources(client, self._settings, profile)
                discovery = Discovery(self._settings, profile, client, store, sources, "panel")
                has_begun.set_result(discovery.begin())
                if has_begun.result():
                    discovery.run()
        except Exception as problem:
            if not has_begun.done():
                has_begun.set_exception(problem)
                return
            # Without the message, which can quote a listing or an address. The page says that the
            # search stopped.
            log.warning("The search stopped: %s", type(problem).__name__)


def next_search_at(store: Store, now: datetime) -> datetime | None:
    """When the button works again. None when it works now."""
    last = store.last_search_at()
    allowed = last + PAUSE if last else now
    return allowed if allowed > now else None


def search_view(
    store: ReadOnlyStore, settings: Settings, profile: Profile | None, is_demo: bool, now: datetime
) -> schemas.SearchView:
    progress = store.search_progress()
    is_running = progress is not None and progress.is_running(now)
    next_at = next_search_at(store, now)
    blocked: schemas.SearchBlocked | None = None
    if is_demo:
        blocked = "demo"
    elif profile is None:
        blocked = "profile"
    elif is_running:
        blocked = "running"
    elif next_at:
        blocked = "pause"
    history = [_finished(row) for row in store.recent_searches(_HISTORY)]
    return schemas.SearchView(
        blocked=blocked,
        next_at=next_at,
        sources=expected_sources(settings, profile) if profile else None,
        progress=_progress(progress, is_running) if progress else None,
        history=history,
    )


def _progress(progress: SearchProgress, is_running: bool) -> schemas.SearchProgress:
    is_over = progress.stage in {"done", "offline", "failed"}
    return schemas.SearchProgress(
        is_running=is_running,
        # The program was closed in the middle of it.
        stage=progress.stage if is_running or is_over else "failed",
        origin=progress.origin,
        started_at=progress.started_at,
        total=progress.total,
        readings=progress.readings,
    )


def _finished(row: SearchRow) -> schemas.FinishedSearch:
    listings = row.listings
    return schemas.FinishedSearch(
        id=row.id,
        origin=row.origin,
        started_at=as_time(row.started_at) if row.started_at else None,
        finished_at=as_time(row.finished_at),
        listings=listings,
        new=row.found,
        known=max(0, listings - row.found) if listings is not None else None,
        suitable=row.suitable,
        failed_sources=row.failed_sources,
        readings=row.readings,
    )
