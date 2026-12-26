"""The daily run: one search a day, and one short message about what is new.

It finds and it tells. Preparing an application, creating a draft in Gmail and asking a paid AI are
other permissions. They stand in `bot.py`, `gmail.py` and `assistant.py`, which this module never
loads, and the message has no button that leads there.

`python -m internship_agent.daily` does what is due and ends. Windows starts it again and again
(`windows_task.py`), so nothing has to run in between. How far a day is stands in the database. A
restart, a crash or a second program therefore goes on from there, and repeats nothing.
"""

import html
import logging
import sys
from collections.abc import Callable, Sequence
from contextlib import closing, suppress
from datetime import UTC, date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from .agenda import WARSAW
from .discovery import Discovery, build_sources
from .errors import place_of
from .locks import only_one
from .pipeline import SearchResult, best_first
from .private_files import owner_only
from .profile import Profile
from .settings import (
    Settings,
    SettingsError,
    home_folder,
    load_settings,
    settings_for_a_warning,
)
from .startup import SetupProblem, own_chat, own_profile
from .store import DAILY_RUN, LAST_RUN, Store, StoredJob, StoreError
from .telegram import LONGEST_MESSAGE, Chat, TelegramError
from .texts import Texts
from .web import reading_client, telling_client

# Not `__name__`: that is "__main__" when Windows starts this module.
log = logging.getLogger("internship_agent.daily")

# 'untold': the search is done, and Telegram did not take the message.
Outcome = Literal["nothing", "busy", "offline", "untold", "told"]

# How long to wait after each attempt that failed. After the last one, the day is given up.
_WAITS = tuple(timedelta(minutes=minutes) for minutes in (30, 60, 120, 180, 240))
_MOST_TRIES = len(_WAITS) + 1
_LONGEST_NAME = 120
_MOST_SOURCES = 5  # that are named when they could not be read
# In both languages, because the profile that names the language can be what is broken.
_CANNOT_RUN = (
    "⚠️ Günlük arama çalışamadı. Nedenini görmek için bilgisayarında şunu çalıştır: "
    "<code>internship-agent daily</code>\n\n"
    "⚠️ The daily search could not run. To see why, run this on your computer: "
    "<code>internship-agent daily</code>"
)


class DailyRun(BaseModel):
    """How far one day is."""

    day: date  # in Poland
    tries: int = 0
    tried_at: datetime | None = None
    search: int | None = None  # its number in the history, once something could be read
    found: int = 0
    failed_sources: list[str] = []
    told: int = 0  # listings


def is_due(now: datetime, run_at: str | None, last_run: str | None) -> bool:
    """Once a day after `run_at` in Poland, wherever the computer is. None: never.

    A computer that was off or asleep at that time finds it still due when it wakes up.
    """
    if run_at is None:
        return False
    here = now.astimezone(WARSAW)
    hour, minute = map(int, run_at.split(":"))
    return here.date().isoformat() != last_run and (here.hour, here.minute) >= (hour, minute)


def run_day(now: datetime) -> date:
    return now.astimezone(WARSAW).date()


def run_today(store: Store, now: datetime) -> DailyRun:
    """What was done today. A new day begins with nothing."""
    today = run_day(now)
    with suppress(ValidationError):  # also when nothing is saved
        run = DailyRun.model_validate_json(store.get_meta(DAILY_RUN) or "")
        if run.day == today:
            return run
    return DailyRun(day=today)


class Daily:
    def __init__(
        self,
        store: Store,
        profile: Profile,
        chat: Chat,
        search: Callable[[], SearchResult | None],
        run_at: str | None,
        lock: Path,
    ) -> None:
        self._store = store
        self._chat = chat
        self._search = search
        self._run_at = run_at
        self._lock = lock
        self._most = profile.max_offers_per_day
        self._text = Texts(profile.message_language)

    def step(self, now: datetime) -> Outcome:
        """Do what is due now, if anything is."""
        if not self._may_try(now):
            return "nothing"
        with only_one(self._lock) as is_only:
            if not is_only:
                return "busy"
            # The other program may have finished the day a moment ago.
            return self._try(now) if self._may_try(now) else "nothing"

    def _may_try(self, now: datetime) -> bool:
        if not is_due(now, self._run_at, self._store.get_meta(LAST_RUN)):
            return False
        run = run_today(self._store, now)
        if not run.tries or run.tried_at is None:
            return True
        if run.tries >= _MOST_TRIES:
            return False
        # A clock that was set back must not make this wait for hours.
        return not timedelta(0) <= now - run.tried_at < _WAITS[run.tries - 1]

    def _try(self, now: datetime) -> Outcome:
        before = run_today(self._store, now)
        # Saved first: a search that ends the program must not begin again and again.
        run = self._save(before, tries=before.tries + 1, tried_at=now)
        if run.search is None:
            result = self._search()
            if result is None:  # The student searches right now. That was no attempt.
                self._save(before)
                return "busy"
            if result.number is not None:
                run = self._save(
                    run,
                    search=result.number,
                    found=result.found,
                    failed_sources=result.failed_sources,
                )
            elif run.tries < _MOST_TRIES:
                return "offline"
            else:
                log.warning("No source could be read all day. The next search is tomorrow.")
        return self._tell(run)

    def _tell(self, run: DailyRun) -> Outcome:
        """Listings are noted after Telegram has taken them: told twice is better than never."""
        waiting = sorted(self._store.untold_jobs(), key=best_first)
        chosen = waiting[: max(self._most - run.told, 0)]
        head = self._head(run, len(chosen), len(waiting) - len(chosen))
        try:
            for message, job_ids in _messages(head, chosen, self._text):
                self._chat.send(message)
                self._store.note_told(job_ids)
                run = self._save(run, told=run.told + len(job_ids))
        except TelegramError as error:
            log.warning("Telegram did not take the message: %s", error)
            return "untold"
        if run.search is not None:
            self._store.note_offers(run.search, run.told)
        self._store.set_meta(LAST_RUN, run.day.isoformat())
        return "told"

    def _head(self, run: DailyRun, chosen: int, left: int) -> str:
        lines = [self._text("daily_head", date=f"{run.day:%d.%m.%Y}")]
        if run.search is None:
            lines.append(self._text("daily_offline"))
        else:
            lines.append(self._text("daily_found", found=run.found))
        if run.failed_sources:
            names = ", ".join(run.failed_sources[:_MOST_SOURCES])
            more = len(run.failed_sources) - _MOST_SOURCES
            names += f" +{more}" if more > 0 else ""
            lines.append(self._text("source_failed", sources=html.escape(names, quote=False)))
        lines.append(self._text("daily_fitting" if chosen else "daily_none", count=chosen))
        if left:
            lines.append(self._text("daily_more", count=left))
        return "\n".join(lines)

    def _save(self, run: DailyRun, **changes: object) -> DailyRun:
        run = run.model_copy(update=changes)
        self._store.set_meta(DAILY_RUN, run.model_dump_json())
        return run


def _messages(
    head: str, jobs: Sequence[StoredJob], text: Texts
) -> list[tuple[str, tuple[int, ...]]]:
    """As few messages as Telegram allows, each with the listings that are in it."""
    messages: list[tuple[str, tuple[int, ...]]] = [(head, ())]
    for stored in jobs:
        entry = _entry(stored, text)
        so_far, job_ids = messages[-1]
        if len(so_far) + len(entry) + 2 > LONGEST_MESSAGE:
            messages.append((entry, (stored.id,)))
        else:
            messages[-1] = (f"{so_far}\n\n{entry}", (*job_ids, stored.id))
    return messages


def _entry(stored: StoredJob, text: Texts) -> str:
    """Company, position, whether the student may apply, score and link, and nothing else.

    The reasons and the travel time are left out, because they tell where the student lives and
    when the student has classes.
    """
    job, decision = stored.job, stored.decision
    assert decision is not None, "only judged listings are told"
    lines = [f"<b>{_short(job.title)}</b>", _short(job.company or job.source)]
    if decision.eligibility:
        lines.append(text(f"may_apply_{decision.eligibility}"))
    lines.append(f"{text('score')}: <b>{decision.score}/100</b>")
    lines.append(f'<a href="{html.escape(job.url)}">{text("open")}</a>')
    return "\n".join(lines)


def _short(value: str) -> str:
    value = " ".join(value.split())
    if len(value) > _LONGEST_NAME:
        value = f"{value[: _LONGEST_NAME - 1].rstrip()}…"
    return html.escape(value, quote=False)


def make_step(settings: Settings, now: datetime) -> Outcome:
    """One attempt with everything it needs, and nothing more: two clients that can do little."""
    profile = own_profile(settings)
    with (
        reading_client() as reader,
        telling_client() as teller,
        closing(Store(settings.database)) as store,
    ):
        chat = own_chat(teller, settings)
        sources = build_sources(reader, settings, profile)
        # Without an assistant, so the free rules read the listings, whatever AI_MODE says.
        discovery = Discovery(settings, profile, reader, store, sources, "daily")
        daily = Daily(store, profile, chat, discovery.search, settings.run_at, settings.daily_lock)
        return daily.step(now)


def _log_to(path: Path) -> None:
    """Only what this program itself says. Other libraries would write addresses with keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=200_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M"))
    owner_only(path)
    own = logging.getLogger("internship_agent")
    own.addHandler(handler)
    own.setLevel(logging.INFO)
    own.propagate = False


_SAID: dict[Outcome, str] = {
    "busy": "Another search is running. Trying again later.",
    "offline": "No source could be read. Trying again later.",
    "untold": "The search is done, the message is not. Trying again later.",
    "told": "Done for today.",
}


def _warn(home: Path, now: datetime) -> None:
    """Says on Telegram that the run is broken, once a day at most, because nobody looks into a log.

    The reason stays on this computer: it can name a file or a part of the profile. Without
    Telegram, the dashboard and `internship-agent daily` still say how old the last run is.
    """
    settings = settings_for_a_warning(home)
    if not is_due(now, settings.run_at, None):
        return
    marker, today = settings.daily_lock.with_name("daily.warned"), run_day(now).isoformat()
    if marker.exists() and marker.read_bytes() == today.encode():
        return
    with telling_client() as teller:
        chat = own_chat(teller, settings)
        marker.write_bytes(today.encode())  # Before the message: without it, one would follow
        try:  # every half hour.
            chat.send(_CANNOT_RUN)
        except TelegramError:
            marker.unlink()
            raise


def main() -> None:
    home, now = home_folder(), datetime.now(UTC)
    _log_to(home / "private" / "run" / "daily.log")
    try:
        outcome = make_step(load_settings(home), now)
    except (SetupProblem, SettingsError, StoreError) as problem:
        log.error("Nothing was done. %s", problem)
    except Exception as error:
        log.error("Unexpected problem: %s", place_of(error))
    else:
        if outcome != "nothing":
            log.info("%s", _SAID[outcome])
        return
    with suppress(SetupProblem, SettingsError, TelegramError, OSError):
        _warn(home, now)
    sys.exit(1)


if __name__ == "__main__":
    main()
