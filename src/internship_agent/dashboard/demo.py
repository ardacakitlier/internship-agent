"""Builds the fictional home folder that `internship-agent dashboard --demo` reads.

The dashboard then works exactly as it does with real data. Scores, reasons, limits and costs go
through the agent's own code, so the demo cannot show something the program does not do.
"""

import random
import re
import tempfile
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise, product
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from ..agenda import CalendarEvent, midnight
from ..budget import AiBudget, Attempt
from ..cv import CvDetails, compose
from ..cv_files import CvFiles, plan_cv
from ..cv_pdf import write_cv
from ..identity import FIRST_PARTY
from ..models import Assessment, Job, LanguageNeed, Letter, Reading, SearchProgress
from ..profile import Profile
from ..scoring import decide
from ..settings import Settings, demo_settings
from ..skills import keywords
from ..sources.adzuna import Adzuna
from ..store import CV_IN_USE, REPLIES_READ_AT, Store, Tokens
from ..text import normalize
from ..texts import Texts
from ..transit import Point, RoughCommute, table_path, write_table
from .demo_data import (
    CITY_LIMITS,
    DEMO_CV,
    DEMO_PROFILE,
    EVENTS,
    LISTINGS,
    PLACES,
    ROLES,
    Listing,
    Meeting,
)

_LATEST_SEARCH_HOUR = 8
_HISTORY_DAYS = 45
_FIRST_CV_DAYS_AGO = 18  # Before that, the student sent a file of their own.
_TIMEZONE = ZoneInfo("Europe/Warsaw")
_SHOWN_FOR = 10  # days that a listing stays on the web


@contextmanager
def demo_home(now: datetime | None = None) -> Iterator[Settings]:
    """A temporary folder, deleted afterwards. Nothing of the real one is opened."""
    with tempfile.TemporaryDirectory(prefix="internos-demo-", ignore_cleanup_errors=True) as folder:
        yield build_demo(Path(folder), now or datetime.now(UTC))


def build_demo(home: Path, now: datetime) -> Settings:
    # Earlier for somebody who opens the demo at night, so that today has a search too.
    search_hour = min(_LATEST_SEARCH_HOUR, max(0, now.astimezone(_TIMEZONE).hour - 1))
    settings = demo_settings(
        home,
        AI_MODE="economy",
        # Made-up prices, so that the estimate can be shown.
        AI_PRICES="claude-haiku-5-5:0.10/0.50,claude-opus-5-6:4/20",
        TELEGRAM_BOT_TOKEN="demo",
        TELEGRAM_CHAT_ID="demo",
        GMAIL_ADDRESS="demo",
        GMAIL_APP_PASSWORD="demo",
        ANTHROPIC_API_KEY="demo",
        ADZUNA_APP_ID="demo",
        ADZUNA_APP_KEY="demo",
        READ_JOB_ALERTS="true",
        READ_REPLIES="true",
        RUN_AT=f"{search_hour:02d}:00",
        AI_BUDGET_TIMEZONE=_TIMEZONE.key,
    )
    settings.private.mkdir(parents=True)
    profile = Profile.model_validate(DEMO_PROFILE)
    (settings.private / "profile.yaml").write_text(
        yaml.safe_dump(DEMO_PROFILE, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    settings.cv_details.write_text(
        yaml.safe_dump(DEMO_CV, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    older = profile.model_copy(update={"skills": profile.skills[:4]})
    own = write_cv(compose(older, CvDetails()), now)
    (settings.home / profile.cv_path).write_bytes(own.content)
    commute = RoughCommute(profile.home.point, profile.campus.point if profile.campus else None)
    _write_travel_times(settings.private / "transit", profile, commute)
    store = _DemoStore(settings, profile, commute, now)
    store.fill()
    store.save_as(settings.database)
    store.close()
    return settings


def _write_travel_times(folder: Path, profile: Profile, commute: RoughCommute) -> None:
    """What a search would have worked out from the timetable, for a stop every 500 m or so."""
    folder.mkdir()
    stops = [
        (lat / 1000, lon / 1000)
        for lat, lon in product(range(52_090, 52_370, 4), range(20_850, 21_280, 7))
    ]
    reach = [(*stop, float(commute.minutes_to(stop))) for stop in stops if _is_in_city(stop)]
    write_table(table_path(folder, "home"), profile.home.point, reach)


def _is_in_city(stop: Point) -> bool:
    """Whether a line from the stop to the east crosses the limits an odd number of times."""
    lat, lon = stop
    crossings = 0
    for (lat1, lon1), (lat2, lon2) in pairwise((*CITY_LIMITS, CITY_LIMITS[0])):
        if (lat1 > lat) != (lat2 > lat):
            crossings += lon < lon1 + (lat - lat1) / (lat2 - lat1) * (lon2 - lon1)
    return crossings % 2 == 1


def _readings(shown: Sequence[Listing], has_problem: bool) -> list[Reading]:
    """What each made-up company and service would have answered. One of them can be down."""
    found: Counter[tuple[str, str]] = Counter()
    for listing in shown:
        for source in filter(None, (listing.source, listing.also_on)):
            found[_reader(source, listing.company)] += 1
    everybody = dict.fromkeys(_reader(one.source, one.company) for one in LISTINGS)
    down = next(one for one in everybody if one not in found) if has_problem else None
    return [
        Reading(
            provider=provider,
            name=name,
            listings=found[provider, name],
            problem="unreachable" if (provider, name) == down else None,
        )
        for provider, name in everybody
    ]


def _reader(source: str, company: str) -> tuple[str, str]:
    if source in FIRST_PARTY:
        return source, company
    name = Adzuna.name if source == "adzuna" else "email alerts"
    return name.lower(), name


class _DemoStore(Store):
    """Moves listings through the real steps, and then sets when each step happened."""

    def __init__(
        self, settings: Settings, profile: Profile, commute: RoughCommute, now: datetime
    ) -> None:
        super().__init__(":memory:")
        self._settings = settings
        self._profile = profile
        self._now = now
        self._today = now.astimezone(_TIMEZONE).date()
        self._commute = commute
        self._random = random.Random(7)  # the same demo every time
        self._numbers: dict[int, Listing] = {}
        self._details = CvDetails.model_validate(DEMO_CV)
        self._cvs = CvFiles(self, settings.home / profile.cv_path, settings.cvs)
        search = now.astimezone(_TIMEZONE).replace(
            hour=int((settings.run_at or "08:00")[:2]), minute=0, second=0, microsecond=0
        )
        # The newest search is always over.
        self._last_search = search if search + timedelta(minutes=30) <= now else _days(search, 1)

    def fill(self) -> None:
        by_day = Counter(listing.days_ago for listing in LISTINGS)
        for days_ago in reversed(range(_HISTORY_DAYS)):
            if days_ago == _FIRST_CV_DAYS_AGO:
                self.set_meta(CV_IN_USE, str(self._make_cv(None, days_ago)))
            offered = 0
            for listing in (item for item in LISTINGS if item.days_ago == days_ago):
                offered += self._play(listing)
            self._add_finished_search(days_ago, by_day[days_ago], offered)
            self._use_ai(days_ago)
        self.set_meta(REPLIES_READ_AT, self._at(0, 12).astimezone(UTC).isoformat())
        self._add_calendar()

    def save_as(self, path: Path) -> None:
        file = Store(path)  # creates the file with the same tables
        self._db.backup(file._db)
        file.close()

    def _at(self, days_ago: int, minutes: float) -> datetime:
        return _days(self._last_search, days_ago) + timedelta(minutes=minutes)

    def _play(self, listing: Listing) -> bool:
        job = self._job(listing)
        copies = [job.model_copy(update={"source": listing.also_on})] if listing.also_on else []
        self.add_jobs([job, *copies])
        job_id = int(self._db.execute("SELECT MAX(id) FROM jobs").fetchone()[0])
        assessment = _assessment(listing)
        if listing.by_rules:
            found, text = keywords(job, self._profile), Texts(self._profile.message_language)
            assessment = assessment.model_copy(
                update={
                    "skill_match": found.score,
                    "reasons_for": found.reasons_for(),
                    "reasons_against": found.reasons_against(text),
                }
            )
        decision = decide(
            job, assessment, self._profile, self._commute, lambda _: None, listing.by_rules
        )
        self.save_evaluation(job_id, assessment, decision)
        self._numbers[job_id] = listing
        if listing.is_closed:
            closed = _stored(self._at(0, 1))
            self._db.execute("UPDATE jobs SET closed_at = ? WHERE id = ?", (closed, job_id))
        steps = self._apply_outcome(job_id, listing)

        minute = self._random.uniform(1, 4)
        for kind, delay in {"found": 0.0, "offered": 2.0, **steps}.items():
            at = _stored(self._at(listing.days_ago, minute + delay))
            self._db.execute(
                "UPDATE events SET at = ? WHERE job_id = ? AND kind = ?", (at, job_id, kind)
            )
            if kind in steps:
                self._db.execute("UPDATE drafts SET updated_at = ? WHERE job_id = ?", (at, job_id))
        self._db.commit()
        self._answer(job_id, listing)
        return listing.outcome not in {"new", "rejected"}

    def _make_cv(self, job_id: int | None, days_ago: int) -> int:
        stored = self.job(job_id) if job_id else None
        plan = plan_cv(self._profile, self._details, stored.job if stored else None)
        number = self._cvs.build(plan, stored, self._now).version.id
        self._set_time_of_last_cv(self._at(days_ago, 15))
        return number

    def _cv_for_draft(self, job_id: int) -> int:
        chosen = self._cvs.chosen_for(job_id)
        return (chosen.version or self._cvs.keep_own(chosen.path.read_bytes())).id

    def _set_time_of_last_cv(self, at: datetime) -> None:
        self._db.execute(
            "UPDATE cvs SET saved_at = ? WHERE id = (SELECT MAX(id) FROM cvs)", (_stored(at),)
        )
        self._db.commit()

    def _answer(self, job_id: int, listing: Listing) -> None:
        for kind, days in listing.answers:
            at = self._at(listing.days_ago - days, self._random.uniform(30, 400))
            is_open = not listing.is_judged and (kind, days) == listing.answers[-1]
            self.add_reply(f"demo {job_id} {days}", kind, at, job_id, 1 if is_open else None)
            if is_open or kind in {"received", "unclear", "undelivered"}:
                continue
            self.set_stage(job_id, kind, 1)
            judged_at = at + timedelta(minutes=self._random.uniform(5, 90))
            self._set_time_of_last_event(judged_at)
            if listing.interview and (kind, days) == listing.answers[-1]:
                self._plan(job_id, listing.interview)
                self._set_time_of_last_event(judged_at + timedelta(minutes=1))

    def _set_time_of_last_event(self, at: datetime) -> None:
        self._db.execute(
            "UPDATE events SET at = ? WHERE id = (SELECT MAX(id) FROM events)", (_stored(at),)
        )
        self._db.commit()

    def _plan(self, job_id: int, meeting: Meeting) -> None:
        day = self._today
        for weekdays in meeting.days:
            following = (day + timedelta(days=number) for number in range(1, 8))
            day = next(one for one in following if one.weekday() in weekdays)
        start, end = _clock(day, meeting.start), _clock(day, meeting.end)
        self.plan_interview(job_id, start, end, meeting.place, self._now)

    def _add_calendar(self) -> None:
        monday = self._today - timedelta(days=self._today.weekday())
        events = []
        for week, (weekday, start, end, title) in product(range(2), EVENTS):
            day = monday + timedelta(weeks=week, days=weekday)
            if start:
                events.append(CalendarEvent(title, _clock(day, start), _clock(day, end)))
            else:
                next_day = midnight(day + timedelta(days=1))
                events.append(
                    CalendarEvent(title, midnight(day), next_day, is_all_day=True, is_busy=False)
                )
        self.save_calendar("personal", events)
        self._db.execute("UPDATE calendars SET saved_at = ?", (_stored(self._at(2, 40)),))
        self._db.commit()

    def _apply_outcome(self, job_id: int, listing: Listing) -> dict[str, float]:
        """Returns the later steps, each with its delay in minutes."""
        outcome = listing.outcome
        if outcome == "rejected":
            self.set_status(job_id, "rejected")
        if outcome in {"new", "rejected"}:
            return {}
        self.set_status(job_id, "offered")
        if listing.has_own_cv:
            self._make_cv(job_id, listing.days_ago)
        reaction = self._random.uniform(25, 300)
        if outcome == "offered":
            return {}
        if outcome == "skipped":
            self.skip_job(job_id)
            return {"skipped": reaction}
        letter = Letter(subject="Demo application", body="This letter is made up.")
        self.save_draft(job_id, letter, "demo")
        self.link_draft_message(job_id, job_id)
        steps = {"drafted": reaction}
        answer = reaction + self._random.uniform(4, 40)
        if outcome in {"unclear", "failed", "created", "by_draft"}:
            known = len(self.cvs())
            version = self._cv_for_draft(job_id)
            if len(self.cvs()) > known:
                self._set_time_of_last_cv(self._at(listing.days_ago, answer))
            self.claim_draft(job_id, job_id, "demo", cv_id=version)
            steps["creating"] = answer
            answer += 0.5
        if outcome in {"created", "by_draft"}:
            self.mark_created(job_id, f"demo-{job_id}", f"demo-{job_id}", is_confirmed=True)
        if outcome == "by_draft":
            steps["created"] = answer
            answer += self._random.uniform(5, 60)
        if outcome in {"by_draft", "manual"}:
            self.mark_applied(job_id, "manual")
        elif outcome == "unclear":
            self.set_draft_status(job_id, "unclear")
        elif outcome == "failed":
            self.set_draft_status(job_id, "failed", "connection")
        elif outcome == "cancelled":
            self.cancel_draft(job_id, job_id)
        if outcome != "draft":
            steps["manual" if outcome == "by_draft" else outcome] = answer
        return steps

    def _job(self, listing: Listing) -> Job:
        is_remote = listing.place == "remote"
        point = PLACES.get(listing.place) if listing.has_address else None
        slug = re.sub(r"\W+", "-", normalize(f"{listing.company} {listing.title}")).strip("-")
        posted = None
        if listing.source in FIRST_PARTY:
            posted = self._at(listing.days_ago, -60 * self._random.uniform(12, 90))
        return Job(
            source=listing.source,
            title=listing.title,
            company=listing.company,
            location="Remote, Poland" if is_remote else f"Warszawa, {listing.place}",
            url=f"https://example.com/careers/{slug}",
            description=_description(listing),
            is_remote=is_remote,
            posted_at=posted,
            closes_at=None
            if listing.closes_in is None
            else self._now + timedelta(days=listing.closes_in),
            lat=point[0] if point else None,
            lon=point[1] if point else None,
        )

    def _add_finished_search(self, days_ago: int, found: int, offered: int) -> None:
        shown = {
            job_id: listing
            for job_id, listing in self._numbers.items()
            if listing.days_ago < days_ago + _SHOWN_FOR
        }
        has_problem = days_ago in {6, 13, 29}
        readings = _readings(list(shown.values()), has_problem)
        started = self._at(days_ago, 0)
        finished = self._at(days_ago, self._random.uniform(7, 9))
        self.add_search(
            found,
            offered,
            int(has_problem),
            started_at=started,
            listings=sum(reading.listings for reading in readings),
            suitable=self.count_recommended(shown),
            readings=readings,
        )
        self._db.execute(
            "UPDATE searches SET finished_at = ? WHERE id = (SELECT MAX(id) FROM searches)",
            (_stored(finished),),
        )
        self._db.commit()
        progress = SearchProgress(
            token="demo",
            origin="daily",
            started_at=started,
            updated_at=finished,
            stage="done",
            total=len(readings),
            readings=readings,
        )
        self.claim_search(progress, finished)

    def _use_ai(self, days_ago: int) -> None:
        """Through the real ledger, with its clock set to that day."""
        settings, moment = self._settings, self._at(days_ago, 5)
        budget = AiBudget(self, settings, lambda: moment)
        is_weekend = moment.weekday() >= 5
        readings = 6 if days_ago == 0 else self._random.randint(1, 4 if is_weekend else 8)
        letters = 1 if days_ago == 0 else self._random.choice((0, 0, 1, 1, 2, 3))
        for _ in range(readings):
            call = budget.reserve("assessment", settings.assess_model)
            if self._random.random() < 0.03:
                budget.finish(call, "failed")
                continue
            tokens = Tokens(self._random.randint(1900, 3600), self._random.randint(450, 1100))
            budget.finish(call, "ok", [Attempt(settings.assess_model, tokens)])
        for _ in range(letters):
            call = budget.reserve("letter", settings.letter_model)
            tokens = Tokens(self._random.randint(1500, 2600), self._random.randint(700, 1500))
            budget.finish(call, "ok", [Attempt(settings.letter_model, tokens)])
        for _ in range(self._random.randint(0, 7)):
            self.add_cache_hit(
                "assessment", settings.assess_model, moment.astimezone(UTC).isoformat()
            )


def _days(moment: datetime, count: int) -> datetime:
    """The same time on an earlier day, also across a change of the clocks."""
    return moment - timedelta(days=count)


def _clock(day: date, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), _TIMEZONE)


def _stored(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _assessment(listing: Listing) -> Assessment:
    role = ROLES[listing.role]
    return Assessment(
        is_internship=True,
        skill_match=listing.skill_match,
        listing_language="pl" if listing.needs[0][0] == "pl" else "en",
        required_languages=[LanguageNeed(code=code, level=level) for code, level in listing.needs],
        weekly_hours=listing.hours,
        runs_during_term=False if listing.is_summer else (True if listing.hours else None),
        office_address=_address(listing),
        reasons_for=list(role.reasons_for),
        reasons_against=list(role.reasons_against),
    )


def _address(listing: Listing) -> str | None:
    if listing.place == "remote" or not listing.has_address:
        return None
    return f"ul. Przykładowa {10 + len(listing.company)}, {listing.place}"


def _working_model(listing: Listing) -> str:
    if listing.office_days is None:
        return ""
    days = f", {listing.office_days} days a week in the office" if listing.office_days else ""
    return f"\n• Hybrid work{days}"


def _how_to_apply(listing: Listing) -> list[str]:
    """Search engines and alert emails leave this out, so then it stays open."""
    if listing.source not in FIRST_PARTY:
        return []
    if listing.outcome == "manual":
        return ["How to apply\nPlease apply through our careers page only."]
    return ["How to apply\nSend your CV to jobs@example.com."]


def _description(listing: Listing) -> str:
    role = ROLES[listing.role]
    names = {"en": "English", "pl": "Polish"}
    languages = " and ".join(f"{names[code]} ({level})" for code, level in listing.needs)
    hours = f"{listing.hours} hours per week" if listing.hours else "To be agreed"
    period = "July to September" if listing.is_summer else "At least three months"
    place = _address(listing) or ("Remote" if listing.place == "remote" else "Warsaw")
    parts = [
        f"{listing.company} is a made-up company in this demo. {role.summary}",
        "What you will do\n" + "\n".join(f"• {task}" for task in role.tasks),
        "What we look for\n"
        + "\n".join(f"• {item}" for item in (*role.wanted, listing.asks) if item),
        *(["Nice to have\n" + "\n".join(f"• {item}" for item in role.bonus)] if role.bonus else []),
        f"Details\n• Working time: {hours}\n• Period: {period}\n• Languages: {languages}\n"
        f"• Office: {place}" + _working_model(listing),
        *_how_to_apply(listing),
    ]
    return "\n\n".join(parts)
