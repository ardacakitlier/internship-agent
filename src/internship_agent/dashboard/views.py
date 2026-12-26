"""Turns stored data into answers of the API. Scores, limits and free hours are not worked out
here: they come from the same code that the agent itself uses."""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from ..agenda import overdue_since
from ..budget import AiBudget
from ..cv_files import ChosenCv
from ..draft_check import way_to_apply
from ..eligibility import Trip, check
from ..identity import FIRST_PARTY
from ..models import Decision, Job
from ..profile import WEEKDAYS, Profile
from ..requirements import welcome_for_beginners
from ..schedule import (
    LONGEST_SHIFT_HOURS,
    SHORTEST_SHIFT_HOURS,
    available_weekly_hours,
    counted_hours,
    longest_free_slot,
    weekly_travel_hours,
)
from ..scoring import trip_of
from ..settings import CallLimits, Settings
from ..skills import Keywords, Need, StudentSkills, keywords
from ..store import LAST_RUN, AiUsage
from ..texts import Texts
from ..workplace import place_of
from . import schemas
from .positions import position_of
from .queries import JobRow, Page, ReadOnlyStore

STRONG_MATCH = 80
_CHART_DAYS = 14
_LIST_LENGTH = 5
_ACTIVITY_LENGTH = 8


def as_time(stored: str) -> datetime:
    """SQLite's CURRENT_TIMESTAMP is UTC, but does not say so."""
    return datetime.fromisoformat(stored).replace(tzinfo=UTC)


def as_stored(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def local_day(stored: str, timezone: ZoneInfo) -> date:
    return as_time(stored).astimezone(timezone).date()


def web_link(url: str) -> str | None:
    """Listings are written by strangers, so only a plain web address becomes a link.

    'https://known-company.com@other.example' opens the second one, so it does not count.
    """
    try:
        parts = urlsplit(url)
        is_plain = parts.scheme in {"http", "https"} and parts.hostname and "@" not in parts.netloc
    except ValueError:
        return None
    return url if is_plain else None


def _commute(
    decision: Decision, trip: Trip, weekly_hours: int | None, minutes: int
) -> schemas.Commute:
    days = trip.office_days
    can_tell = days is not None or decision.workplace != "hybrid"
    return schemas.Commute(
        minutes=minutes,
        is_exact=trip.is_exact,
        campus_minutes=trip.from_campus,
        points=decision.commute_points,
        weekly_hours=weekly_travel_hours(minutes, weekly_hours, days) if can_tell else None,
        is_at_least=days is None,
    )


def _skill(need: Need) -> schemas.SkillNeed:
    return schemas.SkillNeed(
        options=list(need.options),
        is_optional=need.is_optional,
        yours=need.yours,
        level=need.level,
    )


def _keywords(found: Keywords) -> schemas.KeywordParts:
    return schemas.KeywordParts(
        start=found.start,
        skills=[
            schemas.CountedSkill(**_skill(one.need).model_dump(), worth=one.worth, most=one.most)
            for one in found.counted
        ],
        worth=found.worth,
        asked=found.asked,
        for_skills=found.for_skills,
        most_for_skills=found.most_for_skills,
        interests=found.interests,
        for_interests=found.for_interests,
        most_for_interests=found.most_for_interests,
    )


class Jobs:
    """Describes openings the way one student sees them."""

    def __init__(self, profile: Profile | None) -> None:
        self._profile = profile
        self._good = profile.min_score if profile else Profile.model_fields["min_score"].default
        self.strong = max(STRONG_MATCH, self._good)
        self._skills = StudentSkills(profile.skills, profile.skill_levels) if profile else None

    def match(self, row: JobRow) -> schemas.Match | None:
        decision = row.stored.decision
        if decision is None:
            return None
        level: schemas.MatchLevel
        if decision.has_conflict:
            level = "ruled_out"
        elif decision.score >= self.strong:
            level = "strong"
        else:
            level = "good" if decision.score >= self._good else "weak"
        return schemas.Match(
            score=decision.score,
            level=level,
            # Older versions stored only that something rules a listing out.
            eligibility="not_eligible" if decision.has_conflict else decision.eligibility,
            assessed_by="rules" if decision.by_rules else "ai",
        )

    def _trip(self, decision: Decision) -> Trip:
        """As it was judged. A university that the student took out of the profile is left out."""
        trip = trip_of(decision)
        knows_campus = self._profile is not None and self._profile.campus is not None
        return trip if knows_campus else trip._replace(from_campus=None)

    def summary(self, row: JobRow) -> schemas.JobSummary:
        stored = row.stored
        job, decision, assessment = stored.job, stored.decision, stored.assessment
        weekly_hours = assessment.weekly_hours if assessment else None
        workplace = place_of(job, decision)
        commute = None
        if decision and decision.commute_minutes is not None and workplace != "remote":
            trip = self._trip(decision)
            commute = _commute(decision, trip, weekly_hours, decision.commute_minutes)
        return schemas.JobSummary(
            id=stored.id,
            title=job.title,
            company=job.company,
            location=job.location,
            workplace=workplace,
            office_days=decision.office_days if decision else None,
            source=job.source,
            status=stored.status,
            position=position_of(job.title),
            listing=row.listing,
            beginners=welcome_for_beginners(job),
            application=row.application,
            match=self.match(row),
            commute=commute,
            weekly_hours=weekly_hours,
            found_at=as_time(row.found_at) if row.found_at else None,
            posted_at=_with_timezone(job),
            closes_on=row.closes_on,
        )

    def detail(
        self,
        row: JobRow,
        store: ReadOnlyStore,
        interviews: Sequence[schemas.PlannedInterview],
        cv: ChosenCv | None,
    ) -> schemas.JobDetail:
        stored = row.stored
        assessment = stored.assessment
        season: dict[bool | None, schemas.Season] = {True: "term", False: "summer"}
        events = store.events_of(stored.id)
        return schemas.JobDetail(
            **self.summary(row).model_dump(),
            url=web_link(stored.job.url),
            is_official=stored.job.source in FIRST_PARTY,
            method=way_to_apply(stored),
            chosen_cv=schemas.ChosenCv(
                version=cv.version.id if cv.version else None, is_for_listing=cv.is_for_listing
            )
            if cv
            else None,
            description=stored.job.description,
            sources=store.sources_of(stored.id) or [stored.job.source],
            office_address=assessment.office_address if assessment else None,
            season=season.get(assessment.runs_during_term) if assessment else None,
            requirements=self._requirements(row),
            skills=[_skill(need) for need in self._skills.needs(stored.job)]
            if self._skills
            else None,
            score=self._score(row),
            # What `requirements` says is not repeated here.
            reasons_for=assessment.reasons_for[:3] if assessment else [],
            reasons_against=assessment.reasons_against[:3] if assessment else [],
            profile_changed=self.has_changed_since(row),
            application_detail=self._application(row),
            interview=interviews[0] if interviews else None,
            history=[
                schemas.JobEvent(kind=event.kind, at=as_time(event.at), detail=event.detail)
                for event in events
            ],
            is_history_complete=bool(events) and events[0].kind == "found",
        )

    def has_changed_since(self, row: JobRow) -> bool | None:
        """Whether the profile is another one than the listing was judged with."""
        key = row.stored.decision.profile_key if row.stored.decision else None
        return key != self._profile.judging_key() if key and self._profile else None

    def _score(self, row: JobRow) -> schemas.ScoreParts | None:
        profile, assessment, decision = self._profile, row.stored.assessment, row.stored.decision
        if profile is None or assessment is None or decision is None:
            return None
        skills = min(100, assessment.skill_match)
        # Older versions did not store the points of the trip, but took them off as well.
        lost = (
            skills - decision.score if decision.commute_points is None else decision.commute_points
        )
        if max(0, skills - lost) != decision.score:
            return None  # better no explanation than one that does not add up
        found = keywords(row.stored.job, profile) if decision.by_rules else None
        return schemas.ScoreParts(
            skills=skills,
            commute=lost,
            minimum=profile.min_score,
            keywords=_keywords(found) if found and found.score == skills else None,
        )

    def _requirements(self, row: JobRow) -> list[schemas.Requirement] | None:
        profile, assessment, decision = self._profile, row.stored.assessment, row.stored.decision
        if profile is None or assessment is None or decision is None:
            return None
        checks = check(row.stored.job, assessment, profile, self._trip(decision), decision.by_rules)
        return [
            schemas.Requirement(
                kind=one.kind,
                state=one.state,
                is_optional=one.is_optional,
                text=schemas.BothLanguages(tr=one.say(Texts("tr")), en=one.say(Texts("en"))),
                quote=one.quote or None,
            )
            for one in checks
        ]

    def _application(self, row: JobRow) -> schemas.ApplicationDetail | None:
        if row.application is None:
            return None
        state = row.application
        was_tried = state in {"creating", "unclear", "unconfirmed", "failed"}
        return schemas.ApplicationDetail(
            state=state,
            changed_at=as_time(row.changed_at) if row.changed_at else None,
            attempted_at=as_time(row.attempted_at) if was_tried and row.attempted_at else None,
            problem=row.problem if state == "failed" else None,
            is_retry_safe=state == "failed" if was_tried else None,
            open_reply=row.open_reply,
            cv_version=row.cv_id,
        )

    def application(self, row: JobRow) -> schemas.ApplicationSummary:
        assert row.application is not None
        return schemas.ApplicationSummary(
            job_id=row.stored.id,
            title=row.stored.job.title,
            company=row.stored.job.company,
            source=row.stored.job.source,
            state=row.application,
            method=way_to_apply(row.stored),
            match=self.match(row),
            changed_at=as_time(row.changed_at) if row.changed_at else None,
            open_reply=row.open_reply,
        )


def _with_timezone(job: Job) -> datetime | None:
    posted = job.posted_at
    return posted.replace(tzinfo=UTC) if posted and posted.tzinfo is None else posted


def overview(
    store: ReadOnlyStore,
    profile: Profile | None,
    settings: Settings,
    budget: AiBudget,
    now: datetime,
    interviews: Sequence[schemas.PlannedInterview],
) -> schemas.Overview:
    jobs = Jobs(profile)
    states = store.count_by_state()
    searches = store.recent_searches(_ACTIVITY_LENGTH)
    last = searches[0] if searches else None
    week_ago = as_stored(now - timedelta(days=7))
    # The list on Discover comes from the same query, so its length is this number.
    best, _ = store.find_jobs(Page(1, _LIST_LENGTH), only_open_matches=True)
    _, strong = store.find_jobs(Page(1, 1), min_score=jobs.strong, only_open_matches=True)
    _, submitted = store.find_applications(Page(1, 1), group="submitted")
    _, open_replies = store.find_applications(Page(1, 1), group="open_reply")
    return schemas.Overview(
        first_name=profile.name.split()[0] if profile and profile.name.strip() else None,
        discovered=_discovered(store, settings.budget_timezone, now),
        strong_matches=strong,
        strong_match_score=jobs.strong,
        attention=schemas.Attention(
            offered=states["offered"],
            draft=states["draft"],
            created=states["created"],
            failed=states["failed"],
            unclear=states["unclear"],
            unconfirmed=states["unconfirmed"],
            replies=open_replies,
            without_time=len(store.interviews_without_time()),
        ),
        next_interview=interviews[0] if interviews else None,
        applied=submitted,
        applied_last_7_days=store.count_applied_since(week_ago),
        applications=states,
        top_matches=[jobs.summary(row) for row in best],
        recent=[jobs.summary(row) for row in store.newest_jobs(_LIST_LENGTH)],
        activity=_activity(store),
        last_search=schemas.LastSearch(
            finished_at=as_time(last.finished_at),
            found=last.found,
            offered=last.offered,
            failed_sources=last.failed_sources,
        )
        if last
        else None,
        run_at=settings.run_at,
        overdue_since=overdue_since(now, settings.run_at, store.get_meta(LAST_RUN)),
        ai=_ai_summary(settings, budget),
    )


def first_whole_day(store: ReadOnlyStore, timezone: ZoneInfo) -> date | None:
    """Since when it is recorded what happens to listings. None when nothing is yet."""
    if since := store.history_since():
        # An older version ran before, so a part of that day is missing.
        return local_day(since, timezone) + timedelta(days=1)
    first_found = store.first_found()
    return local_day(first_found, timezone) if first_found else None


def _discovered(store: ReadOnlyStore, timezone: ZoneInfo, now: datetime) -> schemas.Discovered:
    """Counts only what was recorded. A day without a record is left out, not shown as zero."""
    week_ago, since = as_stored(now - timedelta(days=7)), store.history_since()
    is_whole_week = since is None or since <= week_ago
    today = now.astimezone(timezone).date()
    first = first_whole_day(store, timezone) or today + timedelta(days=1)
    first = max(first, today - timedelta(days=_CHART_DAYS - 1))
    # One day more than needed, because midnight in UTC is another moment.
    found = store.first_times("found", as_stored(now - timedelta(days=_CHART_DAYS + 1)))
    per_day = Counter(local_day(at, timezone) for at in found)
    return schemas.Discovered(
        total=sum(store.count_by_status().values()),
        last_7_days=len(store.first_times("found", week_ago)) if is_whole_week else None,
        per_day=[
            schemas.DailyCount(day=day, count=per_day[day])
            for day in (first + timedelta(days=n) for n in range((today - first).days + 1))
        ],
    )


def _activity(store: ReadOnlyStore) -> list[schemas.Activity]:
    items = [
        schemas.Activity(
            kind=event.kind,
            at=as_time(event.at),
            job_id=event.job_id,
            title=event.title,
            company=event.company,
        )
        for event in store.recent_events(_ACTIVITY_LENGTH)
    ]
    items += [
        schemas.Activity(
            kind="search",
            at=as_time(search.finished_at),
            found=search.found,
            offered=search.offered,
        )
        for search in store.recent_searches(_ACTIVITY_LENGTH)
    ]
    return sorted(items, key=lambda item: item.at, reverse=True)[:_ACTIVITY_LENGTH]


def _quota(used: int, limit: int) -> schemas.Quota:
    return schemas.Quota(used=used, limit=limit, remaining=max(0, limit - used))


def _fallback(budget: AiBudget) -> schemas.Fallback | None:
    fallback = budget.fallback()
    if fallback is None:
        return None
    return schemas.Fallback(
        is_on=fallback.is_on,
        assessments=fallback.assessments,
        letters=fallback.letters,
        problem=fallback.problem_kind,  # never the message of the provider
    )


def _ai_summary(settings: Settings, budget: AiBudget) -> schemas.AiSummary:
    today = budget.usage("day")
    return schemas.AiSummary(
        mode=settings.ai_mode,
        assessments_today=_quota(today.assessments, settings.assess_limits.per_day),
        letters_today=_quota(today.letters, settings.letter_limits.per_day),
        fallback=_fallback(budget),
    )


def cost_of(usage: AiUsage) -> schemas.Cost:
    calls = usage.assessments + usage.letters
    is_known = calls == 0 or usage.without_cost < calls
    return schemas.Cost(
        usd=usage.cost_usd if is_known else None, calls_without_price=usage.without_cost
    )


def _input_tokens(usage: AiUsage) -> int:
    return usage.tokens.input + usage.tokens.cache_read + usage.tokens.cache_write


def _totals(usage: AiUsage, assessments: int, letters: int) -> schemas.UsageTotals:
    return schemas.UsageTotals(
        assessments=_quota(usage.assessments, assessments),
        letters=_quota(usage.letters, letters),
        requests=usage.requests,
        failed=usage.failed,
        cache_hits=usage.cache_hits,
        input_tokens=_input_tokens(usage),
        output_tokens=usage.tokens.output,
        cost=cost_of(usage),
    )


def usage(settings: Settings, budget: AiBudget, days: int) -> schemas.Usage:
    reading, writing = settings.assess_limits, settings.letter_limits
    return schemas.Usage(
        mode=settings.ai_mode,
        assess_model=settings.assess_model,
        letter_model=settings.letter_model,
        timezone=settings.budget_timezone.key,
        has_prices=bool(settings.prices),
        today=_totals(budget.usage("day"), reading.per_day, writing.per_day),
        month=_totals(budget.usage("month"), reading.per_month, writing.per_month),
        fallback=_fallback(budget),
        history=[
            schemas.DailyUsage(
                day=day,
                assessments=used.assessments,
                letters=used.letters,
                cache_hits=used.cache_hits,
                input_tokens=_input_tokens(used),
                output_tokens=used.tokens.output,
                cost=cost_of(used),
            )
            for day, used in budget.daily_usage(days)
        ],
    )


def profile_view(
    profile: Profile, settings: Settings, has_imported_classes: bool
) -> schemas.ProfileView:
    free = [longest_free_slot(profile, index) for index in range(len(WEEKDAYS))]
    return schemas.ProfileView(
        name=profile.name,
        education=schemas.EducationView(
            university=profile.education.university,
            degree=profile.education.degree,
            year=profile.education.year,
            graduation=profile.education.graduation,
        ),
        skills=profile.skills,
        skill_levels=profile.skill_levels,
        interests=profile.interests,
        languages=[
            schemas.Language(code=code, level=level) for code, level in profile.languages.items()
        ],
        availability=schemas.Availability(
            work_start=f"{profile.work_start:%H:%M}",
            work_end=f"{profile.work_end:%H:%M}",
            weekly_hours=available_weekly_hours(profile),
            shortest_shift_hours=SHORTEST_SHIFT_HOURS,
            longest_shift_hours=LONGEST_SHIFT_HOURS,
            has_imported_classes=has_imported_classes,
            days=[
                schemas.DayPlan(
                    day=day,
                    busy=[
                        schemas.BusyTime(
                            start=f"{block.start:%H:%M}",
                            end=f"{block.end:%H:%M}",
                            label=block.label,
                        )
                        for block in sorted(
                            profile.weekly_busy.get(day, []), key=lambda block: block.start
                        )
                    ],
                    free_hours=hours,
                    counted_hours=counted_hours(hours),
                )
                for day, hours in zip(WEEKDAYS, free, strict=True)
            ],
        ),
        commute=schemas.CommutePreferences(
            max_minutes=profile.max_commute_minutes, accepts_remote=profile.accept_remote
        ),
        min_score=profile.min_score,
        max_offers_per_day=profile.max_offers_per_day,
        has_cv=(settings.home / profile.cv_path).is_file(),
    )


def _state_of(*values: str) -> schemas.IntegrationState:
    if all(values):
        return "configured"
    return "incomplete" if any(values) else "not_configured"


def _last_uses(store: ReadOnlyStore) -> dict[schemas.Integration, schemas.IntegrationUse]:
    """What the agent recorded while it worked. Sources of listings are only counted together."""
    uses: dict[schemas.Integration, schemas.IntegrationUse] = {}
    if ai := store.last_ai_result():
        uses["claude"] = schemas.IntegrationUse(worked=ai[0], at=datetime.fromisoformat(ai[1]))
    if offer := store.last_event(
        ["offered", "notified"]
    ):  # Noted after Telegram accepted the message.
        uses["telegram"] = schemas.IntegrationUse(worked=True, at=as_time(offer.at))
    if mail := store.last_mail_result():
        # A refused draft still means that Gmail accepted the sign-in.
        worked = mail.detail not in {"login", "account", "connection"}
        uses["gmail"] = schemas.IntegrationUse(worked=worked, at=as_time(mail.at))
    if inbox := store.last_inbox_result():
        uses["replies"] = schemas.IntegrationUse(
            worked=inbox[0], at=datetime.fromisoformat(inbox[1])
        )
    if link := store.last_calendar_result():
        uses["calendar"] = schemas.IntegrationUse(
            worked=link[0], at=datetime.fromisoformat(link[1])
        )
    return uses


def settings_view(
    store: ReadOnlyStore, settings: Settings, version: str, is_demo: bool
) -> schemas.SettingsView:
    """Says whether something is set up, never what the key, address or chat is."""
    uses, files = _last_uses(store), settings.gmail
    gmail = _state_of(
        *(path.name if path.is_file() else "" for path in (files.client, files.token))
    )
    mailbox = _state_of(settings.gmail_address, settings.gmail_app_password)
    claude: schemas.IntegrationState = "off"
    if settings.use_claude:
        # Without a key, the student may still be signed in through the `ant` program.
        claude = "configured" if settings.has_claude_key else "unverified"
    inbox: schemas.IntegrationState = "configured" if mailbox == "configured" else "incomplete"
    states: dict[schemas.Integration, schemas.IntegrationState] = {
        "claude": claude,
        "telegram": _state_of(settings.telegram_token, settings.telegram_chat_id),
        "gmail": gmail,
        "replies": inbox if settings.read_replies else "off",
        "job_alerts": inbox if settings.read_alerts else "off",
        "calendar": _state_of(settings.calendar_url),
        "adzuna": _state_of(settings.adzuna_app_id, settings.adzuna_app_key),
    }

    def limits(calls: CallLimits) -> schemas.Limits:
        return schemas.Limits(per_day=calls.per_day, per_month=calls.per_month)

    return schemas.SettingsView(
        run_at=settings.run_at,
        creates_gmail_drafts=files.token.is_file(),
        ai=schemas.AiSettings(
            mode=settings.ai_mode,
            assess_model=settings.assess_model,
            letter_model=settings.letter_model,
            assessments=limits(settings.assess_limits),
            letters=limits(settings.letter_limits),
            timezone=settings.budget_timezone.key,
        ),
        integrations=[
            schemas.IntegrationView(
                name=name,
                state=state,
                last_use=uses.get(name) if state in {"configured", "unverified"} else None,
            )
            for name, state in states.items()
        ],
        version=version,
        is_demo=is_demo,
    )
