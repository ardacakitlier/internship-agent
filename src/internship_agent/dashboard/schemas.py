"""Everything the API can say.

Each answer lists its fields here one by one, so a new column or setting stays private until
someone adds it on purpose.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from ..agenda import EntryKind
from ..application_method import Method
from ..cv import AdviceKind
from ..cv_check import CheckName, CheckState
from ..eligibility import CheckKind
from ..eligibility import CheckState as RequirementState
from ..errors import AiProblem
from ..models import (
    Cefr,
    Eligibility,
    EventDetail,
    MailProblem,
    Reading,
    ReplyKind,
    SearchOrigin,
    SearchStage,
    SkillLevel,
    Workplace,
)
from ..profile import Weekday
from ..settings import AiMode
from ..skills import SkillKind
from ..store import CvKind, EventKind, JobStatus, ListingState, Operation
from .positions import Position

ApplicationState = Literal[
    "offered", "draft", "creating", "unclear", "created", "failed", "cancelled", "skipped",
    "unconfirmed",  # only from versions that could still send emails
    # Submitted. 'applied' waits for an answer, and the student recorded the others.
    "applied", "interview", "job_offer", "rejection",
]  # fmt: skip
MatchLevel = Literal["strong", "good", "weak", "ruled_out"]
Assessor = Literal["ai", "rules"]
Season = Literal["summer", "term"]
Beginners = Literal["first_year", "no_experience"]
Period = Literal["day", "month"]
ActivityKind = Literal["search"] | EventKind
# 'open_reply': the company answered, and the student has not said what it means.
ApplicationGroup = Literal["submitted", "open_reply"]
Integration = Literal[
    "claude", "telegram", "gmail", "replies", "job_alerts", "calendar", "adzuna"
]  # fmt: skip
# Why the student cannot start a search now. 'pause': the last one was a few minutes ago.
SearchBlocked = Literal["demo", "profile", "running", "pause"]
IntegrationState = Literal["configured", "incomplete", "unverified", "not_configured", "off"]


class ErrorBody(BaseModel):
    code: str = Field(description="Stable name of the problem, for example 'job_not_found'")
    message: str


class ErrorAnswer(BaseModel):
    error: ErrorBody


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    is_demo: bool
    version: str
    has_database: bool = Field(description="False until the agent has run once")


class Match(BaseModel):
    score: int = Field(
        ge=0,
        le=100,
        description="How well skills and interests fit, less a long trip. It says nothing about "
        "whether the student may apply",
    )
    level: MatchLevel = Field(
        description="'good' reaches the student's own minimum score. 'ruled_out', whatever the "
        "score is: a requirement is clearly not met"
    )
    eligibility: Eligibility | None = Field(
        description="Whether the student may apply. 'conditional' depends on something the listing "
        "leaves open. Null when an older version judged it and found nothing against it"
    )
    assessed_by: Assessor


class Commute(BaseModel):
    minutes: int
    is_exact: bool = Field(description="False: the trip to the city centre, for lack of an address")
    campus_minutes: int | None = Field(description="From the university. Null when it is not known")
    points: int | None = Field(
        description="What a long trip took off the score. Null when an older version judged it"
    )
    weekly_hours: float | None = Field(
        description="On the way in a week, both ways. Null when the listing does not say enough"
    )
    is_at_least: bool = Field(
        description="The days are not stated: `weekly_hours` is for the fewest that hold the work"
    )


class JobSummary(BaseModel):
    id: int
    title: str
    company: str
    location: str
    workplace: Workplace
    office_days: int | None = Field(description="A week, when hybrid work says so")
    source: str
    status: JobStatus
    position: Position = Field(description="The kind of work that the title names")
    listing: ListingState = Field(
        description="'closed': the company's own page does not show it any more. 'expired': the "
        "last day is over. 'unseen': no source has shown it for 30 days"
    )
    beginners: Beginners | None = Field(
        description="Only when the listing itself says that they are welcome"
    )
    application: ApplicationState | None
    match: Match | None = Field(description="Null until the listing is assessed")
    commute: Commute | None
    weekly_hours: int | None = Field(description="Null when the listing does not say")
    found_at: datetime | None = Field(description="Null when found before this was recorded")
    posted_at: datetime | None
    closes_on: date | None = Field(description="The last day to apply, when the listing says so")


class JobPage(BaseModel):
    items: list[JobSummary]
    total: int
    page: int
    page_size: int
    pages: int


class Counted(BaseModel):
    value: str
    count: int


class CountedPosition(BaseModel):
    value: Position
    count: int


class JobFilterOptions(BaseModel):
    locations: list[Counted]
    positions: list[CountedPosition]
    statuses: dict[JobStatus, int]


class BothLanguages(BaseModel):
    tr: str
    en: str


class Requirement(BaseModel):
    """What the listing demands besides skills, compared with the profile of today."""

    kind: CheckKind
    state: RequirementState = Field(
        description="'unclear': the listing leaves open whether the student meets it. 'info' is no "
        "requirement"
    )
    is_optional: bool = Field(description="Nice to have. It never rules a listing out")
    text: BothLanguages
    quote: str | None = Field(
        description="The sentence of the listing. Plain text from a stranger. Never render it as "
        "HTML"
    )


class SkillNeed(BaseModel):
    """A technology that the listing names. Of several options, any one is enough."""

    options: list[str]
    is_optional: bool = Field(description="Nice to have")
    yours: str | None = Field(description="The skill of the profile that covers it")
    level: SkillLevel | None = Field(
        description="How well the student knows it. Null when it is missing, or when the profile "
        "does not say"
    )


class CountedSkill(SkillNeed):
    worth: int = Field(description="What it brings of `most`: 0 when it is missing")
    most: int


class KeywordParts(BaseModel):
    """`start`, `for_skills` and `for_interests` make up the points for skills and interests."""

    start: int
    skills: list[CountedSkill]
    worth: int = Field(description="What the skills bring together")
    asked: int = Field(
        description="What `worth` is a part of. More than the skills could bring when a listing "
        "names too few of them to say much"
    )
    for_skills: int = Field(description="That part of `most_for_skills`")
    most_for_skills: int
    interests: list[str]
    for_interests: int
    most_for_interests: int


class ScoreParts(BaseModel):
    """The score is `skills`, less `commute`, and never below zero."""

    skills: int = Field(
        description="Fit with skills and interests, judged by the AI or by keywords"
    )
    commute: int = Field(description="What a long trip took off")
    minimum: int = Field(description="The student's own limit for a recommendation")
    keywords: KeywordParts | None = Field(
        description="How `skills` was counted. Null when the AI judged it, or when the count is "
        "another one today because the profile or the rules changed"
    )


class JobEvent(BaseModel):
    kind: EventKind
    at: datetime
    detail: EventDetail | None = Field(
        description="Why there is no draft, how it is known that there is one, or what an answer "
        "of the company seems to say"
    )


class ApplicationDetail(BaseModel):
    state: ApplicationState
    changed_at: datetime | None
    attempted_at: datetime | None = Field(
        description="When a draft was last asked for. Null when none was, or once there is one"
    )
    problem: MailProblem | None = Field(
        description="Why there is no draft. Null for failures before this was recorded"
    )
    is_retry_safe: bool | None = Field(
        description="True when there is certainly no draft, false when there may be one. "
        "Null when nothing was tried"
    )
    open_reply: ReplyKind | None = Field(
        description="What the company's answer seems to say, by local rules. "
        "Null once the student has said what it means"
    )
    cv_version: int | None = Field(
        description="The version of the CV in the draft. Null when there is none, or when that was "
        "not recorded yet"
    )


class Clash(BaseModel):
    """Something else at the time of an interview."""

    title: str
    start: str
    end: str


class PlannedInterview(BaseModel):
    """Times are those of the clock in Warsaw, wherever the page is opened."""

    job_id: int
    title: str
    company: str
    day: date
    start: str
    end: str
    place: str
    link: str | None = Field(description="A web address in the place, for an online interview")
    travel_minutes: int | None = Field(
        description="From home, when the interview is at the address of the listing"
    )
    leave_at: str | None = Field(description="To be there ten minutes early")
    google_link: str = Field(description="Opens Google Calendar with this interview filled in")
    clashes: list[Clash]


class ChosenCv(BaseModel):
    """What goes with an application that is prepared now."""

    version: int | None = Field(description="Null for the student's own file")
    is_for_listing: bool


class JobDetail(JobSummary):
    url: str | None = Field(description="Null when the link is not a web address")
    is_official: bool = Field(description="Whether the link leads to the company's own page")
    method: Method = Field(
        description="How the company takes applications, by local rules. With 'portal' there is no "
        "draft. No draft names a recipient, whatever stands here"
    )
    chosen_cv: ChosenCv | None = Field(description="Null without a profile")
    description: str = Field(description="Plain text from a stranger. Never render it as HTML")
    sources: list[str]
    office_address: str | None
    season: Season | None = Field(description="Null when not stated")
    requirements: list[Requirement] | None = Field(
        description="Null until assessed, or without a profile"
    )
    skills: list[SkillNeed] | None = Field(
        description="Named in the listing, the required ones first. Null without a profile"
    )
    score: ScoreParts | None = Field(
        description="Null until assessed, without a profile, or if the parts do not add up"
    )
    reasons_for: list[str]
    reasons_against: list[str]
    profile_changed: bool | None = Field(
        description="True when the profile changed after score and reasons were written. "
        "Null when that is not known"
    )
    application_detail: ApplicationDetail | None
    interview: PlannedInterview | None = Field(description="The next one, if it has a time")
    history: list[JobEvent]
    is_history_complete: bool = Field(description="False when it began before events were recorded")


class ApplicationSummary(BaseModel):
    job_id: int
    title: str
    company: str
    source: str
    state: ApplicationState
    method: Method = Field(description="How the company takes applications, by local rules")
    match: Match | None
    changed_at: datetime | None = Field(description="Null when it was not recorded")
    open_reply: ReplyKind | None = Field(description="An answer the student has not judged yet")


class ApplicationPage(BaseModel):
    items: list[ApplicationSummary]
    total: int
    page: int
    page_size: int
    pages: int
    states: dict[ApplicationState, int] = Field(description="Of all applications, not this page")


class Fallback(BaseModel):
    is_on: bool
    assessments: Period | None = Field(description="Which limit is used up")
    letters: Period | None
    problem: AiProblem | None = Field(description="Why the last AI request failed")


class Quota(BaseModel):
    used: int
    limit: int
    remaining: int


class AiSummary(BaseModel):
    mode: AiMode
    assessments_today: Quota
    letters_today: Quota
    fallback: Fallback | None = Field(description="Null in free mode")


class Activity(BaseModel):
    kind: ActivityKind
    at: datetime
    job_id: int | None = None
    title: str | None = None
    company: str | None = None
    found: int | None = None
    offered: int | None = None


class DailyCount(BaseModel):
    day: date
    count: int


class Discovered(BaseModel):
    total: int
    last_7_days: int | None = Field(description="Null until a whole week is recorded")
    per_day: list[DailyCount] = Field(description="Only days on which it was recorded")


class LastSearch(BaseModel):
    finished_at: datetime
    found: int
    offered: int
    failed_sources: int


class SearchProgress(BaseModel):
    """Of the search that runs now, or ran last."""

    is_running: bool
    stage: SearchStage
    origin: SearchOrigin
    started_at: datetime
    total: int = Field(description="Sources. Every company counts as one")
    readings: list[Reading] = Field(description="Those that are done, in this order")


class FinishedSearch(BaseModel):
    """Searches before version 8 of the database did not record what is null here."""

    id: int
    origin: SearchOrigin | None
    started_at: datetime | None
    finished_at: datetime
    listings: int | None = Field(description="Suitable internships that the sources showed")
    new: int = Field(description="Openings that were not known before")
    known: int | None = Field(description="Seen before, or shown by a second source")
    suitable: int | None = Field(description="Recommended, among all that were shown")
    failed_sources: int
    readings: list[Reading] | None


class SearchView(BaseModel):
    blocked: SearchBlocked | None = Field(description="Null when a search can start now")
    next_at: datetime | None = Field(description="When the pause after the last search is over")
    sources: int | None = Field(description="That a search would read. Null without a profile")
    progress: SearchProgress | None
    history: list[FinishedSearch] = Field(description="The newest first")


class SearchStarted(BaseModel):
    has_started: bool


class Attention(BaseModel):
    """What only the student can move on. Each number is the length of that list of applications."""

    offered: int = Field(description="Offers without an answer")
    draft: int = Field(description="Letters that wait for a draft in Gmail, or for Cancel")
    created: int = Field(description="Drafts in Gmail that the student has not sent yet")
    failed: int = Field(description="Drafts that certainly do not exist")
    unclear: int = Field(description="Drafts that may be in Gmail or not")
    unconfirmed: int = Field(description="Emails of an older version that may have left")
    replies: int = Field(description="Applications with an answer the student has not judged yet")
    without_time: int = Field(description="Interviews whose time is not in the calendar")


class InterviewWithoutTime(BaseModel):
    job_id: int
    title: str
    company: str


class CalendarEntry(BaseModel):
    kind: EntryKind
    title: str
    start: str
    end: str
    place: str
    link: str | None
    is_busy: bool = Field(description="False for what the calendar marks as free time")
    job_id: int | None = Field(description="Only for interviews")
    clashes: list[Clash] = Field(description="Only for interviews")
    top: int = Field(description="Where to draw it, in minutes after midnight")
    bottom: int
    lane: int = Field(description="Things at the same time stand side by side, from 0")
    lanes: int


class FreeTime(BaseModel):
    start: str
    end: str
    top: int
    bottom: int


class CalendarDay(BaseModel):
    day: date
    is_today: bool
    is_past: bool
    all_day: list[str]
    entries: list[CalendarEntry]
    free: list[FreeTime] = Field(
        description="Between the work hours of the profile, from half an hour on. "
        "Empty for the past and the weekend"
    )
    free_hours: float


class ImportedCalendar(BaseModel):
    name: str | None = Field(description="Null for the calendar behind CALENDAR_ICS_URL")
    events: int
    saved_at: datetime


class MapPlace(BaseModel):
    name: str
    x: float
    y: float


class MapBand(BaseModel):
    up_to: int | None = Field(description="Minutes from home. Null: longer than all others")
    squares: list[tuple[int, int]] = Field(description="Column and row, from the north-west")


class CityMap(BaseModel):
    """Warsaw in squares of 500 m, each with the time to its best stop."""

    width: int
    height: int
    bands: list[MapBand]
    river: list[tuple[float, float]]
    districts: list[MapPlace]


class NamedListing(BaseModel):
    job_id: int
    title: str
    company: str


class WantedSkill(BaseModel):
    name: str
    kind: SkillKind
    yours: str | None = Field(description="The skill of the profile that covers it")
    jobs: int = Field(description="How many listings name it")
    required_in: list[int] = Field(description="Numbers of listings")
    optional_in: list[int] = Field(description="Where it is only nice to have")


class LearningStep(BaseModel):
    """A missing skill, and why it is worth learning. The steps before it count as done."""

    name: str
    kind: SkillKind
    missing_in: int = Field(
        description="Listings that require it, and where no other option is met"
    )
    optional_in: int
    completes: list[int] = Field(description="Listings in which no other required skill is missing")
    alternatives: list[str] = Field(description="Skills that all these listings accept instead")
    builds_on: list[str] = Field(description="Skills of the profile that give a head start")
    project: str | None = Field(description="A project of the profile to try it on")


class SkillsView(BaseModel):
    """Counted from listings that are still open and that nothing but the score rules out."""

    jobs: int
    without_skills: int = Field(description="Listings that name no technology")
    nothing_missing: int = Field(
        description="Listings that name some, and require none that the profile lacks"
    )
    wanted: list[WantedSkill] = Field(description="The most wanted first")
    learn: list[LearningStep] = Field(description="The most useful first")
    not_asked_for: list[str] = Field(description="Skills of the profile that no listing names")
    listings: list[NamedListing] = Field(description="Every listing that `wanted` and `learn` name")


class CvEntry(BaseModel):
    title: str
    place: str
    when: str
    address: str = Field(description="Of a web page. Only text, not a link")
    text: str
    points: list[str]
    skills: list[str]


class CvPreview(BaseModel):
    """The CV as it would be made now, from what the student wrote."""

    name: str
    title: str
    contact: list[str] = Field(
        description="Only which details stand there: 'email', 'phone', or the name of a link"
    )
    summary: str
    education: CvEntry
    experience: list[CvEntry]
    projects: list[CvEntry]
    skills: list[str]
    languages: list[str]
    certificates: list[str]
    consent: str
    pages: int
    left_out: list[str] = Field(description="Projects that made room for a single page")
    unprintable: str = Field(description="Letters that the font does not have")


class CvCheck(BaseModel):
    """What a program finds in the file. `found` never holds a contact detail."""

    name: CheckName
    state: CheckState
    found: list[str]


class CvFile(BaseModel):
    """The file that goes with an application."""

    version: int | None = Field(description="Null for the student's own file")
    is_for_listing: bool
    exists: bool = Field(description="False when the file is missing, empty or damaged")
    is_up_to_date: bool | None = Field(
        description="False when a new version would say something else. Null for the own file, and "
        "when the file cannot be sent"
    )
    checks: list[CvCheck]


class CvAdvice(BaseModel):
    """What the CV says about one thing that the listing asks for. Never changed by itself."""

    kind: AdviceKind
    options: list[str]
    is_optional: bool
    yours: str | None = Field(description="The skill, as the CV or the profile writes it")
    listing_word: str | None = Field(description="Only for 'other_word'")
    where: list[str] = Field(description="Jobs and projects of the CV that show it")


class CvVersionView(BaseModel):
    number: int
    kind: CvKind
    saved_at: datetime
    pages: int | None
    listing: NamedListing | None = Field(description="The one it was made for")
    is_in_use: bool = Field(description="Goes with every listing that has no version of its own")
    exists: bool = Field(description="False when the file is missing or damaged")
    sent_to: list[NamedListing]


class CvLetter(BaseModel):
    """That there is a letter, and not what it says."""

    listing: NamedListing
    state: ApplicationState | None
    changed_at: datetime | None
    cv_version: int | None


class CvView(BaseModel):
    listing: NamedListing | None = Field(description="Null for the CV for all listings")
    has_details: bool = Field(description="Whether private/cv.yaml exists")
    preview: CvPreview
    file: CvFile
    advice: list[CvAdvice] | None = Field(
        description="What the listing asks for, the required things first. Null without a listing"
    )
    versions: list[CvVersionView] = Field(description="The newest first")
    letters: list[CvLetter] = Field(description="The newest first")
    listings: list[NamedListing] = Field(description="Open listings, the best match first")


class CommuteTrip(BaseModel):
    job_id: int
    title: str
    company: str
    workplace: Workplace
    office_days: int | None
    match: Match | None
    commute: Commute
    spot: int | None = Field(description="Its number on the map. Null when it lies outside")


class MapSpot(BaseModel):
    """An office, or some that are too close to each other to be told apart on the map."""

    number: int
    x: float
    y: float


class WorkplaceGroup(BaseModel):
    """Open listings of one kind. The values are medians, and null when no listing has one."""

    workplace: Workplace
    jobs: int
    strong_matches: int
    minutes: int | None
    weekly_hours: float | None
    points: int | None


class CommuteView(BaseModel):
    max_minutes: int
    knows_campus: bool
    map: CityMap | None = Field(description="Null until a search has read the timetable")
    groups: list[WorkplaceGroup]
    trips: list[CommuteTrip] = Field(description="To known offices, the shortest first")
    spots: list[MapSpot]
    without_address: int
    outdated: int = Field(description="Trips that belong to an earlier state of the profile")


class CalendarWeek(BaseModel):
    timezone: str
    first_day: date
    last_day: date
    previous_week: date
    next_week: date
    is_current: bool
    now: int = Field(description="Minutes after midnight in this time zone")
    from_hour: int = Field(description="The hours to draw: work hours, and more when needed")
    to_hour: int
    days: list[CalendarDay]
    free_hours: float = Field(description="What is left of this week from now on")
    interviews: list[PlannedInterview] = Field(description="All to come, in every week")
    without_time: list[InterviewWithoutTime]
    calendars: list[ImportedCalendar]


class Overview(BaseModel):
    first_name: str | None
    discovered: Discovered
    strong_matches: int
    strong_match_score: int
    attention: Attention
    next_interview: PlannedInterview | None
    applied: int = Field(description="All submitted applications, whatever the company answered")
    applied_last_7_days: int
    applications: dict[ApplicationState, int]
    top_matches: list[JobSummary]
    recent: list[JobSummary]
    activity: list[Activity]
    last_search: LastSearch | None
    run_at: str | None = Field(description="None: there is no daily search")
    overdue_since: date | None = Field(
        description="The last daily run that finished, when a whole day went by without another one"
    )
    ai: AiSummary


class Cost(BaseModel):
    usd: float | None = Field(description="An estimate from AI_PRICES. Null without prices")
    calls_without_price: int


class UsageTotals(BaseModel):
    assessments: Quota
    letters: Quota
    requests: int
    failed: int
    cache_hits: int
    input_tokens: int
    output_tokens: int
    cost: Cost


class DailyUsage(BaseModel):
    day: date
    assessments: int
    letters: int
    cache_hits: int
    input_tokens: int
    output_tokens: int
    cost: Cost


class Usage(BaseModel):
    mode: AiMode
    assess_model: str
    letter_model: str
    timezone: str
    has_prices: bool
    today: UsageTotals
    month: UsageTotals
    fallback: Fallback | None
    history: list[DailyUsage]


CourseStep = Literal[
    "found", "suggested", "letter", "applied", "answered", "interview", "job_offer"
]  # fmt: skip


class Reached(BaseModel):
    """How many listings got this far, also those that went on or ended after it."""

    step: CourseStep
    count: int
    base: CourseStep | None = Field(description="What `count` is a part of. Null for all listings")
    base_count: int | None
    percent: int | None = Field(
        description="Null when `base_count` is below 10: one more would change it by 10 points"
    )


class Unanswered(BaseModel):
    """An application that nobody has answered for long."""

    job_id: int
    title: str
    company: str
    days: int


class Answers(BaseModel):
    median_days: float | None = Field(
        description="From the application to the answer. Null when no answer has a known time"
    )
    fastest_days: int | None
    slowest_days: int | None
    to_read: int = Field(description="Applications with an answer the student has not judged yet")
    waiting: int = Field(description="Without an answer, for at most `patience_days`")
    patience_days: int
    overdue: list[Unanswered] = Field(description="Without an answer for longer than that")


class GroupNumbers(BaseModel):
    """Listings with something in common. Each number after the first is a part of it."""

    name: str
    listings: int
    suggested: int
    applied: int
    answered: int
    interviews: int


class CompanyNumbers(GroupNumbers):
    search: str = Field(description="Finds every spelling of the name among the listings")


class PositionNumbers(GroupNumbers):
    name: Position


class PeriodNumbers(BaseModel):
    """A week or a month. Everything counts in the one in which it happened."""

    first_day: date
    last_day: date = Field(description="Today for the newest one, which is not over yet")
    found: int
    suggested: int
    applied: int
    answered: int
    ai_requests: int
    ai_cost: Cost


class OperationNumbers(BaseModel):
    operation: Operation
    count: int = Field(description="Listings or letters. One can take more than one request")
    cost: Cost
    usd_each: float | None = Field(description="Of those with a known price")


class AiNumbers(BaseModel):
    has_prices: bool
    requests: int
    cost: Cost
    usd_per_application: float | None = Field(
        description="Everything the AI cost, also for listings that led to nothing, divided by "
        "the submitted applications. Null without a price or an application"
    )
    operations: list[OperationNumbers]


class Analytics(BaseModel):
    """Counted from what the agent recorded, from the first listing until now."""

    first_day: date | None = Field(
        description="Since when each step is recorded. Null when nothing is yet"
    )
    course: list[Reached]
    answers: Answers
    companies: list[CompanyNumbers]
    without_company: int
    positions: list[PositionNumbers]
    sources: list[GroupNumbers]
    weeks: list[PeriodNumbers] = Field(
        description="From Monday, the last twelve. One that began before the recording is left out"
    )
    months: list[PeriodNumbers] = Field(description="The last twelve, with the same rule")
    ai: AiNumbers


class EducationView(BaseModel):
    university: str
    degree: str
    year: int
    graduation: str


class Language(BaseModel):
    code: str
    level: Cefr


class BusyTime(BaseModel):
    start: str
    end: str
    label: str


class DayPlan(BaseModel):
    day: Weekday
    busy: list[BusyTime]
    free_hours: float = Field(description="Longest stretch between work_start and work_end")
    counted_hours: float = Field(
        description="What it adds to the week: nothing below the shortest shift, "
        "and never more than the longest"
    )


class Availability(BaseModel):
    work_start: str
    work_end: str
    weekly_hours: float
    shortest_shift_hours: float
    longest_shift_hours: float
    days: list[DayPlan]
    has_imported_classes: bool = Field(
        description="Whether classes of an imported calendar are among the busy hours"
    )


class CommutePreferences(BaseModel):
    max_minutes: int
    accepts_remote: bool


class ProfileView(BaseModel):
    name: str
    education: EducationView
    skills: list[str]
    skill_levels: dict[str, SkillLevel] = Field(description="Of the skills that have one")
    interests: list[str]
    languages: list[Language]
    availability: Availability
    commute: CommutePreferences
    min_score: int
    max_offers_per_day: int
    has_cv: bool


class IntegrationUse(BaseModel):
    worked: bool
    at: datetime


class IntegrationView(BaseModel):
    name: Integration
    state: IntegrationState
    last_use: IntegrationUse | None = Field(
        description="From the agent's own records. Null when they say nothing about it. "
        "The dashboard never tests a connection itself"
    )


class Limits(BaseModel):
    per_day: int
    per_month: int


class AiSettings(BaseModel):
    mode: AiMode
    assess_model: str
    letter_model: str
    assessments: Limits
    letters: Limits
    timezone: str


class SettingsView(BaseModel):
    run_at: str | None = Field(description="None: there is no daily search")
    creates_gmail_drafts: bool = Field(description="False: test mode, drafts are saved as files")
    ai: AiSettings
    integrations: list[IntegrationView]
    version: str
    is_demo: bool
