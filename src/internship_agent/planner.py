"""The calendar in Telegram: asks when an interview is, says what it clashes with, and reminds."""

import html
import logging
from datetime import UTC, date, datetime, timedelta

from .agenda import (
    WARSAW,
    Entry,
    Interview,
    conflicts,
    due_reminder,
    entries,
    free_stretches,
    leave_home,
    midnight,
    shortest_notice,
)
from .ics import google_link
from .profile import WEEKDAYS, Profile
from .scoring import minutes_to
from .store import Store, StoredJob
from .telegram import LONGEST_MESSAGE, Button, Chat, TelegramError
from .texts import Texts
from .when import WhenError, read_when

log = logging.getLogger(__name__)

_DAYS_SHOWN = 7
_LONGEST_NAME = 80
_MOST_CLASHES = 5  # more would not fit into one message


def _esc(value: str) -> str:
    return html.escape(value, quote=False)


def _name(value: str) -> str:
    """Titles from a calendar can be very long."""
    return _esc(value if len(value) <= _LONGEST_NAME else f"{value[: _LONGEST_NAME - 1]}…")


class Planner:
    def __init__(self, chat: Chat, store: Store, profile: Profile, text: Texts) -> None:
        self._chat = chat
        self._store = store
        self._profile = profile
        self._text = text

    def show(self, stored: StoredJob) -> None:
        """The interview of this application, or the question when it is."""
        now = datetime.now(UTC)
        if self._show_planned(stored.id, now):
            return
        self._store.expect_interview(stored.id)
        text = self._text(
            "ask_time",
            title=_esc(stored.job.title),
            company=_esc(stored.job.company or stored.job.source),
        )
        self._store.ask_time(stored.id, self._chat.send(text))

    def _show_planned(self, job_id: int, now: datetime) -> bool:
        planned = [one for one in self._store.interviews(now) if one.job_id == job_id]
        for interview in planned:
            self._show_interview(interview, self._text("planned"), now)
        return bool(planned)

    def answer(self, message_id: int, text: str) -> bool:
        """Read a reply to the question. False when that message asked for something else."""
        asked = self._store.asked_about(message_id)
        if asked is None:
            return False
        job_id, shown = asked
        now = datetime.now(UTC)
        try:
            when = read_when(text, now)
        except WhenError as error:
            # An answer to this message counts too.
            again = self._chat.send(self._text(f"time_{error.problem}"))
            self._store.ask_time(job_id, again, shown)
            return True
        interview = self._store.plan_interview(job_id, when.start, when.end, when.place, now, shown)
        if interview is None:  # The application went on, or this was the message of another round.
            self._chat.send(self._text("already_handled"))
            self._show_planned(job_id, now)
        else:
            self._show_interview(interview, self._text("planned"), now)
        return True

    def cancel(self, message_id: int) -> None:
        is_dropped = self._store.drop_interview(message_id, datetime.now(UTC))
        self._chat.remove_buttons(message_id)
        self._chat.send(self._text("unplanned" if is_dropped else "already_handled"))

    def remind(self, now: datetime) -> None:
        for interview in self._store.interviews(now):
            if due_reminder(interview, now) is None:
                continue
            left = self._text("time_left", left=self._duration(interview.start - now))
            try:
                self._show_interview(interview, left, now)
            except TelegramError as error:
                # The next round tries again. Until then the buttons must keep working.
                log.warning("A reminder could not be sent: %s", error)

    def _show_interview(self, interview: Interview, heading: str, now: datetime) -> None:
        """An answer to this message moves the interview. It counts as the notice that is due."""
        lines = [
            heading,
            f"<b>{_esc(interview.title)}</b>, {_esc(interview.company)}".removesuffix(", "),
            f"{self._text.day(interview.start.astimezone(WARSAW), True)}, {_hours(interview)}",
        ]
        if interview.place:
            lines.append(f"{self._text('place')}: {_esc(interview.place)}")
        stored = self._store.job(interview.job_id)
        minutes = minutes_to(interview, stored) if stored else None
        if minutes is not None:
            leave = f"{leave_home(interview, minutes):%H:%M}"
            lines.append(self._text("leave_home", minutes=minutes, time=leave))
        first = interview.start.astimezone(WARSAW).date()
        lines += self._clashes(interview, self._entries(first, 2))
        lines += ["", f"<i>{self._text('move_hint')}</i>"]
        buttons = [
            [Button(self._text("to_google"), url=google_link(interview))],
            [Button(self._text("unplan"), f"unplan:{interview.job_id}")],
        ]
        message_id = self._chat.send("\n".join(lines), buttons)
        self._store.ask_time(interview.job_id, message_id, interview.id)
        # Only now: a message that did not arrive has reminded nobody.
        notice = shortest_notice(interview.start, now)
        if notice is not None:
            self._store.set_reminded(interview.id, notice)

    def show_days(self) -> None:
        """What the next days bring, and the free time in them."""
        now = datetime.now(UTC)
        first = now.astimezone(WARSAW).date()
        found = self._entries(first, _DAYS_SHOWN)
        messages = [self._text("days_heading", count=_DAYS_SHOWN)]
        for number in range(_DAYS_SHOWN):
            for line in self._day(first + timedelta(days=number), found, now):
                if len(messages[-1]) + len(line) + 1 > LONGEST_MESSAGE:
                    messages.append(line)
                else:
                    messages[-1] += f"\n{line}"
        open_jobs = self._store.interviews_without_time()
        buttons = [
            [Button(self._text("set_time", title=job.job.title), f"plan:{job.id}")]
            for job in open_jobs
        ]
        for message in messages[:-1]:
            self._chat.send(message)
        self._chat.send(messages[-1], buttons or None)

    def _day(self, day: date, found: list[Entry], now: datetime) -> list[str]:
        start, end = midnight(day), midnight(day + timedelta(days=1))
        today = [one for one in found if one.start < end and start < one.end and one.end > now]
        free = []
        if day.weekday() < len(WEEKDAYS):
            free = [
                f"{begins:%H:%M}–{ends:%H:%M}"
                for begins, ends in free_stretches(self._profile, found, day, now)
            ]
        if not today and not free:
            return []
        lines = ["", f"<b>{self._text.day(day)}</b>"]
        for one in today:
            if one.is_all_day:
                lines.append(f"• {self._title(one)}")
                continue
            hours = f"{max(one.start, start):%H:%M}–{min(one.end, end):%H:%M}"
            place = f" ({_name(one.place)})" if one.place and one.kind == "interview" else ""
            sign = "🗓" if one.kind == "interview" else "•"
            lines.append(f"{sign} {hours} {self._title(one)}{place}")
            if one.kind == "interview":
                lines += self._clashes(one, found)
        if free:
            lines.append(self._text("free_hours", hours=", ".join(free)))
        return lines

    def _entries(self, first: date, days: int) -> list[Entry]:
        events = self._store.calendar_events(midnight(first), midnight(first + timedelta(days)))
        return entries(self._profile.weekly_busy, events, self._store.interviews(), first, days)

    def _title(self, entry: Entry) -> str:
        """The profile may give no name for a class. Everything else always has one."""
        return _name(entry.title) or self._text("class")

    def _clashes(self, interview: Interview | Entry, others: list[Entry]) -> list[str]:
        found = conflicts(interview.start, interview.end, others, interview.job_id)
        more = [f"… +{len(found) - _MOST_CLASHES}"] if len(found) > _MOST_CLASHES else []
        return [
            self._text("clash", hours=f"{one.start:%H:%M}–{one.end:%H:%M}", title=self._title(one))
            for one in found[:_MOST_CLASHES]
        ] + more

    def _duration(self, left: timedelta) -> str:
        hours, minutes = divmod(max(1, round(left.total_seconds() / 60)), 60)
        if hours >= 3:  # Nobody plans by the minute a day ahead.
            return self._text("hours", count=hours + (minutes >= 30))
        parts = [self._text("hours", count=hours)] if hours else []
        parts += [self._text("minutes", count=minutes)] if minutes else []
        return " ".join(parts)


def _hours(interview: Interview) -> str:
    start, end = interview.start.astimezone(WARSAW), interview.end.astimezone(WARSAW)
    return f"{start:%H:%M}–{end:%H:%M}"
