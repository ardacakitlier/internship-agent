"""A search for listings from start to finish: the daily one, and the one of the dashboard's button.

It reads the web, compares what it finds with the profile on this computer, and writes that into the
local database. That is all it can do. Creating a draft in Gmail, writing on Telegram and asking a
paid AI are other permissions. They stand in `bot.py`, `gmail.py`, `telegram.py` and `assistant.py`,
which this module never loads.
"""

import logging
import secrets
from collections.abc import Sequence
from datetime import UTC, datetime

import httpx

from .agenda import with_timetable
from .geocode import Geocoder
from .models import Reading, SearchOrigin, SearchProgress, SearchStage
from .pipeline import SearchResult, search
from .profile import Profile
from .rules import Assistant, RuleAssistant
from .settings import Settings
from .sources import Source
from .sources.adzuna import Adzuna
from .sources.career_boards import CareerBoards
from .sources.companies import DEFAULT_BOARDS
from .store import Store
from .transit import WarsawTransit

log = logging.getLogger(__name__)


def build_sources(client: httpx.Client, settings: Settings, profile: Profile) -> list[Source]:
    sources: list[Source] = [CareerBoards(client, [*DEFAULT_BOARDS, *profile.extra_boards])]
    if settings.adzuna_app_id and settings.adzuna_app_key:
        sources.append(Adzuna(client, settings.adzuna_app_id, settings.adzuna_app_key))
    if settings.read_alerts:
        # Only then, so that a program without alerts never holds what opens an inbox.
        from .sources.email_alerts import EmailAlerts

        sources.append(EmailAlerts(settings.gmail_address, settings.gmail_app_password))
    return sources


def expected_sources(settings: Settings, profile: Profile) -> int:
    """How many `build_sources` reads: every company counts as one."""
    has_adzuna = bool(settings.adzuna_app_id and settings.adzuna_app_key)
    return len(DEFAULT_BOARDS) + len(profile.extra_boards) + has_adzuna + settings.read_alerts


class Discovery:
    def __init__(
        self,
        settings: Settings,
        profile: Profile,
        client: httpx.Client,
        store: Store,
        sources: Sequence[Source],
        origin: SearchOrigin,
        assistant: Assistant | None = None,
        calendar: Store | None = None,
    ) -> None:
        """Without an `assistant`, the free rules read the listings.

        `calendar` has the imported timetable, when `store` lives in memory and has none.
        """
        self._profile = profile
        self._client = client
        self._store = store
        self._sources = sources
        self._origin: SearchOrigin = origin
        self._assistant = assistant or RuleAssistant()
        self._calendar = calendar or store
        self._read_conflicts = settings.ai_mode == "quality"
        # The button is free in every mode, and must not replace what a daily search has paid for.
        self._keeps_ai_answers = assistant is None and settings.use_claude
        campus = profile.campus.point if profile.campus else None
        self.transit = WarsawTransit(settings.private / "transit", profile.home.point, campus)
        self._geocoder = Geocoder(client, store)
        self._progress = _Progress(store, origin, _count(sources))

    def search(self) -> SearchResult | None:
        """None when another search is running. A finished one is in the history already."""
        return self.run() if self.begin() else None

    def begin(self) -> bool:
        """False when another search is running."""
        return self._progress.begin()

    def run(self) -> SearchResult:
        """Only after `begin` has said yes."""
        progress = self._progress
        try:
            self._prepare_timetable()
            progress.enter("sources")
            profile = with_timetable(
                self._profile, self._calendar.calendar_events(), datetime.now(UTC)
            )
            result = search(
                self._sources,
                self._store,
                profile,
                self._assistant,
                self.transit,
                self._geocoder.find,
                self._read_conflicts,
                progress,
                self._keeps_ai_answers,
            )
            if result.was_read:
                result.number = self._store.add_search(
                    result.found,
                    0,
                    sum(1 for reading in result.readings if reading.problem),
                    started_at=progress.started_at,
                    origin=self._origin,
                    listings=result.listings,
                    suitable=result.suitable,
                    readings=result.readings,
                )
        except BaseException:
            progress.enter("failed")
            raise
        progress.enter("done" if result.was_read else "offline")
        return result

    def _prepare_timetable(self) -> None:
        try:
            self.transit.prepare(self._client)
        except (httpx.HTTPError, OSError, ValueError, KeyError) as error:
            # Jobs without a travel time are still worth showing.
            log.warning("No timetable, so no travel times: %s", type(error).__name__)


class _Progress:
    """Writes how far the search is, where every program that uses the database can see it."""

    def __init__(self, store: Store, origin: SearchOrigin, total: int) -> None:
        self._store = store
        self._origin: SearchOrigin = origin
        self._total = total
        self._state = self._new()

    @property
    def started_at(self) -> datetime:
        return self._state.started_at

    def begin(self) -> bool:
        self._state = self._new()
        return self._store.claim_search(self._state, self._state.started_at)

    def _new(self) -> SearchProgress:
        now = datetime.now(UTC)
        return SearchProgress(
            token=secrets.token_hex(8),
            origin=self._origin,
            started_at=now,
            updated_at=now,
            total=self._total,
        )

    def enter(self, stage: SearchStage) -> None:
        self._save(stage=stage)

    def add(self, reading: Reading) -> None:
        self._save(readings=[*self._state.readings, reading])

    def judging(self) -> None:
        """Called for every listing, but written only when enough time has passed."""
        silence = datetime.now(UTC) - self._state.updated_at
        if self._state.stage != "judging" or silence.total_seconds() >= 1:
            self.enter("judging")

    def _save(self, **changes: object) -> None:
        self._state = self._state.model_copy(update={**changes, "updated_at": datetime.now(UTC)})
        self._store.save_progress(self._state)


def _count(sources: Sequence[Source]) -> int:
    return sum(len(one) if isinstance(one, CareerBoards) else 1 for one in sources)
