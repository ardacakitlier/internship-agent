"""Puts the parts together and runs them every day."""

import logging
import time
from datetime import datetime
from pathlib import Path

import anthropic
import httpx

from . import __version__
from .assistant import Assistant, ClaudeAssistant, RuleAssistant
from .bot import Bot
from .budget import AiBudget, open_ledger
from .geocode import Geocoder
from .mailer import FileMailer, GmailMailer, Mailer
from .pipeline import SearchResult, search
from .profile import Profile
from .settings import Settings
from .sources import Source
from .sources.adzuna import Adzuna
from .sources.career_boards import DEFAULT_BOARDS, CareerBoards
from .sources.email_alerts import EmailAlerts
from .store import Store
from .telegram import Chat, TelegramChat, TelegramError
from .texts import Texts
from .transit import WarsawTransit

log = logging.getLogger(__name__)

USER_AGENT = f"internship-agent/{__version__} (personal internship search)"
_POLL_SECONDS = 25
_RETRY_SECONDS = 15


def http_client() -> httpx.Client:
    return httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def build_sources(client: httpx.Client, settings: Settings, profile: Profile) -> list[Source]:
    sources: list[Source] = [CareerBoards(client, [*DEFAULT_BOARDS, *profile.extra_boards])]
    if settings.adzuna_app_id and settings.adzuna_app_key:
        sources.append(Adzuna(client, settings.adzuna_app_id, settings.adzuna_app_key))
    if settings.read_alerts:
        sources.append(EmailAlerts(settings.gmail_address, settings.gmail_app_password))
    return sources


def build_assistant(settings: Settings, budget: AiBudget) -> Assistant:
    if not settings.use_claude:
        return RuleAssistant()
    return ClaudeAssistant(
        anthropic.Anthropic,
        settings.assess_model,
        settings.letter_model,
        budget,
        assess_effort="medium" if settings.ai_mode == "quality" else "low",
        assess_max_tokens=settings.assess_max_tokens,
        letter_max_tokens=settings.letter_max_tokens,
    )


def build_mailer(settings: Settings) -> Mailer:
    if settings.send_emails:
        return GmailMailer(settings.gmail_address, settings.gmail_app_password)
    return FileMailer(settings.private / "outbox")


class App:
    def __init__(
        self,
        settings: Settings,
        profile: Profile,
        client: httpx.Client,
        store: Store,
        chat: Chat,
        cv: Path,
    ) -> None:
        self._profile = profile
        self._client = client
        self._store = store
        self._chat = chat
        self._text = Texts(profile.message_language)
        self._sources = build_sources(client, settings, profile)
        # Opened here and not passed in: `store` may live in memory, as it does for `preview`, and
        # the limits must hold there too.
        self._ledger = open_ledger(settings)
        self.budget = AiBudget(self._ledger, settings)
        self._assistant = build_assistant(settings, self.budget)
        self._read_conflicts = settings.ai_mode == "quality"
        self._transit = WarsawTransit(
            settings.private / "transit", (profile.home.lat, profile.home.lon)
        )
        self._geocoder = Geocoder(client, store)
        self.bot = Bot(
            chat=chat,
            store=store,
            profile=profile,
            assistant=self._assistant,
            mailer=build_mailer(settings),
            cv=cv,
            search=self.search_and_offer,
            run_at=settings.run_at,
            usage=lambda: self.budget.report(self._text),
        )

    def close(self) -> None:
        self._ledger.close()

    def search(self) -> SearchResult:
        try:
            self._transit.prepare(self._client)
        except (httpx.HTTPError, OSError, ValueError, KeyError) as error:
            # Jobs without a travel time are still worth showing.
            log.warning("No timetable, so no travel times: %s", type(error).__name__)
        return search(
            self._sources,
            self._store,
            self._profile,
            self._assistant,
            self._transit,
            self._geocoder.find,
            self._read_conflicts,
        )

    def search_and_offer(self) -> None:
        result = self.search()
        for stored in result.offers:
            self.bot.offer(stored)
            self._store.set_status(stored.id, "offered")
        if result.was_read:
            self._store.add_search(result.found, len(result.offers), len(result.failed_sources))
        lines = [self._text("summary", found=result.found, offered=len(result.offers))]
        if result.failed_sources:
            lines.append(self._text("source_failed", sources=", ".join(result.failed_sources)))
        if result.undecided:
            lines.append(self._text("undecided", count=result.undecided))
        if result.not_assessed:
            lines.append(
                self._text("not_assessed", count=result.not_assessed, error=result.assistant_error)
            )
        self._chat.send("\n".join(lines).replace("<", "&lt;"))


def is_due(now: datetime, run_at: str, last_run: str | None) -> bool:
    """Once a day after run_at, also when the computer was asleep at that moment."""
    hour, minute = map(int, run_at.split(":"))
    return now.date().isoformat() != last_run and (now.hour, now.minute) >= (hour, minute)


def serve(app: App, chat: TelegramChat, store: Store, run_at: str) -> None:
    log.info("Running. Search every day at %s. Stop with Ctrl+C.", run_at)
    is_first = True
    while True:
        try:
            if is_first:
                app.bot.ask_about_unconfirmed()
                is_first = False
            now = datetime.now()
            if is_due(now, run_at, store.get_meta("last_run")):
                # Saved first: a search that crashes must not repeat, and bill, in a loop.
                store.set_meta("last_run", now.date().isoformat())
                app.search_and_offer()
            for event in chat.events(_POLL_SECONDS):
                app.bot.handle(event)
        except TelegramError as error:
            log.warning("%s. Trying again in %s seconds.", error, _RETRY_SECONDS)
            time.sleep(_RETRY_SECONDS)
