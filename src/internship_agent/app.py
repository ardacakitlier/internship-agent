"""Puts the parts together and runs them every day."""

import logging
import time
import traceback
from collections.abc import Sequence
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import anthropic
import httpx

from .assistant import ClaudeAssistant
from .bot import Bot
from .budget import AiBudget, open_ledger
from .cv_files import CvFiles
from .discovery import Discovery, build_sources
from .ics import CalendarError, download, read_calendar
from .inbox import InboxError, open_inbox
from .mailer import FileMailer, GmailMailer, Mailer
from .pipeline import SearchResult
from .profile import Profile
from .replies import Reply, find_replies
from .rules import Assistant, RuleAssistant
from .settings import Settings
from .store import (
    CALENDAR_FAILED_AT,
    LINKED_CALENDAR,
    REPLIES_FAILED_AT,
    REPLIES_READ_AT,
    SentApplication,
    Store,
)
from .telegram import Chat, Event, TelegramChat, TelegramError
from .texts import Texts

log = logging.getLogger(__name__)

_POLL_SECONDS = 25
_RETRY_SECONDS = 15
_REMINDERS_EVERY = timedelta(minutes=1)
_REPLIES_EVERY = timedelta(minutes=30)
_CALENDAR_EVERY = timedelta(hours=3)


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
        self._settings = settings
        self._profile = profile
        self._client = client
        self._store = store
        self._chat = chat
        self._text = Texts(profile.message_language)
        # Opened here and not passed in: `store` may live in memory, as it does for `preview`, and
        # the limits must hold there too.
        self._ledger = open_ledger(settings)
        self.budget = AiBudget(self._ledger, settings)
        self._assistant = build_assistant(settings, self.budget)
        self.discovery = Discovery(
            settings,
            profile,
            client,
            store,
            build_sources(client, settings, profile),
            "daily",
            self._assistant,
            self._ledger,
        )
        self.bot = Bot(
            chat=chat,
            store=store,
            profile=profile,
            assistant=self._assistant,
            mailer=build_mailer(settings),
            cvs=CvFiles(store, cv, settings.cvs),
            search=self.search_and_offer,
            run_at=settings.run_at,
            usage=lambda: self.budget.report(self._text),
        )

    def close(self) -> None:
        self._ledger.close()

    def search(self) -> SearchResult | None:
        return self.discovery.search()

    def search_and_offer(self) -> None:
        result = self.search()
        if result is None:
            self._chat.send(self._text("search_running"))
            return
        for stored in result.offers:
            self.bot.offer(stored)
            self._store.set_status(stored.id, "offered")
        if result.number is not None:
            self._store.note_offers(result.number, len(result.offers))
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

    def say_problem(self) -> None:
        self._chat.send(self._text("unexpected"))

    def read_linked_calendar(self) -> None:
        """Copy the calendar behind CALENDAR_ICS_URL. When that fails, the last copy stays."""
        if not self._settings.calendar_url:
            self._store.delete_calendar(LINKED_CALENDAR)  # the link was taken out of .env
            self._store.delete_meta(CALENDAR_FAILED_AT)
            return
        now = datetime.now(UTC)
        try:
            events = read_calendar(download(self._client, self._settings.calendar_url), now)
        except CalendarError as error:
            log.warning("The calendar link was not read: %s", error)
            if not self._store.get_meta(CALENDAR_FAILED_AT):  # Say it once, not every time.
                reason = self._text(f"calendar_{error.problem}")
                self._chat.send(self._text("calendar_failed", error=reason))
                self._store.set_meta(CALENDAR_FAILED_AT, now.isoformat())
            return
        self._store.save_calendar(LINKED_CALENDAR, events)
        self._store.delete_meta(CALENDAR_FAILED_AT)

    def check_replies(self) -> None:
        """Look for answers to applications, and ask the student what each of them means."""
        applications = self._store.sent_applications() if self._settings.read_replies else []
        if not applications:
            return
        now = datetime.now(UTC)
        address = self._settings.gmail_address
        try:
            with open_inbox(address, self._settings.gmail_app_password) as inbox:
                replies = find_replies(
                    inbox,
                    applications,
                    first_day(applications, self._store.get_meta(REPLIES_READ_AT)),
                    address,
                    self._store.knows_reply,
                    now,
                )
        except InboxError as error:
            log.warning("No answers read: %s", error)
            if not self._store.get_meta(REPLIES_FAILED_AT):  # Say it once, not every half hour.
                reason = self._text(f"inbox_{error.problem}")
                self._chat.send(self._text("replies_failed", error=reason))
                self._store.set_meta(REPLIES_FAILED_AT, now.isoformat())
            return
        self._store.delete_meta(REPLIES_FAILED_AT)
        if all([self._report(reply) for reply in replies]):
            self._store.set_meta(REPLIES_READ_AT, now.isoformat())

    def _report(self, reply: Reply) -> bool:
        """Noted after Telegram has taken the message: told twice is better than never."""
        jobs = [job for number in reply.job_ids if (job := self._store.job(number))]
        try:
            question = self.bot.report_reply(reply.kind, jobs)
        except TelegramError as error:
            log.warning("An answer could not be reported, it is tried again: %s", error)
            return False
        job_id = jobs[0].id if len(jobs) == 1 else None
        self._store.add_reply(reply.key, reply.kind, reply.received_at, job_id, question)
        return True


def _place_of(error: Exception) -> str:
    """Without the message, which could quote an email or a listing."""
    steps = traceback.extract_tb(error.__traceback__)[-4:]
    places = " > ".join(f"{Path(step.filename).name}:{step.lineno}" for step in steps)
    return f"{type(error).__name__} at {places}"


def first_day(applications: Sequence[SentApplication], read_at: str | None) -> date:
    """Where to start reading. Everything is new for an application that was not open last time."""
    last = datetime.fromisoformat(read_at) if read_at else None
    since = min(
        last if last and application.open_since < last else application.applied_at
        for application in applications
    )
    # Days in the inbox follow the student's time zone, and emails can be late.
    return (since - timedelta(days=2)).date()


def is_due(now: datetime, run_at: str | None, last_run: str | None) -> bool:
    """Once a day after run_at, also when the computer was asleep at that moment. None: never."""
    if run_at is None:
        return False
    hour, minute = map(int, run_at.split(":"))
    return now.date().isoformat() != last_run and (now.hour, now.minute) >= (hour, minute)


def serve(app: App, chat: TelegramChat, store: Store, run_at: str | None) -> None:
    searches = f"Search every day at {run_at}" if run_at else "No daily search (RUN_AT=off)"
    log.info("Running. %s. Stop with Ctrl+C.", searches)
    is_unclear = True  # An email may have been on its way when the program ended.
    problem_told_on: date | None = None
    waiting: list[Event] = []
    next_replies = next_calendar = next_reminders = next_question = datetime.now()
    while True:
        try:
            now = datetime.now()
            if is_unclear and now >= next_question:
                # Set first: a question that Telegram refuses must not keep the buttons waiting.
                next_question = now + _REMINDERS_EVERY
                app.bot.ask_about_unconfirmed()
                is_unclear, next_question = False, now
            if now >= next_calendar:  # first, because everything below looks at the timetable
                next_calendar = now + _CALENDAR_EVERY
                app.read_linked_calendar()
            if now >= next_reminders:
                next_reminders = now + _REMINDERS_EVERY
                app.bot.planner.remind(datetime.now(UTC))
            if is_due(now, run_at, store.get_meta("last_run")):
                # Saved first: a search that crashes must not repeat, and bill, in a loop.
                store.set_meta("last_run", now.date().isoformat())
                app.search_and_offer()
            if now >= next_replies:
                # Set first: a failure must not keep the buttons waiting, again and again.
                next_replies = now + _REPLIES_EVERY
                app.check_replies()
            waiting = waiting or chat.events(_POLL_SECONDS)
            while waiting:
                # If this fails, an email may have left without an answer here. The press is not
                # repeated, and the ones after it still wait.
                was_unclear, is_unclear = is_unclear, True
                app.bot.handle(waiting.pop(0))
                is_unclear = was_unclear
        except TelegramError as error:
            log.warning("%s. Trying again in %s seconds.", error, _RETRY_SECONDS)
            time.sleep(_RETRY_SECONDS)
        except Exception as error:
            # A strange listing or email must not end the program without anybody noticing.
            log.error("Unexpected problem, going on: %s", _place_of(error))
            if problem_told_on != date.today():
                problem_told_on = date.today()
                with suppress(TelegramError):
                    app.say_problem()
            time.sleep(_RETRY_SECONDS)
