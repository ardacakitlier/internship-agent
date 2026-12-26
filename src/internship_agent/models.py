"""Data that moves between the sources, the scorer and the chat."""

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Cefr = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
CEFR_ORDER: tuple[Cefr, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")
Workplace = Literal["remote", "hybrid", "office"]
# 'beginner': seen in a course, and needs help to write something. 'intermediate': writes a small
# program alone. 'advanced': has made projects with it alone.
SkillLevel = Literal["beginner", "intermediate", "advanced"]


class Job(BaseModel):
    source: str
    title: str
    url: str
    company: str = ""
    provider_id: str = ""  # "greenhouse:8443383": stays the same when the title or link changes
    team: str = ""
    location: str = ""
    description: str = ""
    is_remote: bool = False
    workplace: Workplace | None = None  # when the source says it; see workplace.py
    posted_at: datetime | None = None
    closes_at: datetime | None = None  # when the source says it; see deadline.py
    lat: float | None = None
    lon: float | None = None


class LanguageNeed(BaseModel):
    code: str = Field(description="ISO 639-1 code, for example 'en' or 'pl'")
    level: Cefr = Field(description="Closest CEFR level; 'fluent' is C1, 'good' is B2")


class Assessment(BaseModel):
    """What the listing says, read by the assistant. Python makes the decision from it."""

    is_internship: bool = Field(
        description="True for an internship, traineeship or student placement"
    )
    skill_match: int = Field(description="0 to 100: fit with the student's skills and interests")
    listing_language: str = Field(description="ISO 639-1 code of the language it is written in")
    required_languages: list[LanguageNeed] = Field(
        description="Only languages the listing states as required, not nice-to-have"
    )
    weekly_hours: int | None = Field(description="Hours per week, or null if not stated")
    runs_during_term: bool | None = Field(
        description="False if it takes place only in the summer break (July to September), "
        "true if it overlaps the academic year, null if not stated"
    )
    office_address: str | None = Field(
        description="Street address or named office building, or null if not stated"
    )
    reasons_for: list[str] = Field(description="Up to 3 short reasons this suits the student")
    reasons_against: list[str] = Field(description="Up to 3 short concerns or missing requirements")


class Letter(BaseModel):
    subject: str
    body: str = Field(description="Greeting and paragraphs, without a closing signature")


# Why there is no draft. Only this word is stored, never the answer of the server.
# 'account': Gmail, the profile and the email do not name the same address.
# 'addressed': the email named a recipient, which no draft of this program may do.
DraftProblem = Literal["login", "account", "refused", "connection", "file", "addressed"]
# 'not_in_drafts': the student looked into Gmail, and it is not there. Versions that could still
# send emails also left 'recipient' and 'not_in_sent' in the history.
MailProblem = DraftProblem | Literal["not_in_drafts", "recipient", "not_in_sent"]
# What an answer to an application seems to say. 'received' only confirms that it arrived.
# 'undelivered' comes from a mail server, and not from the company.
ReplyKind = Literal[
    "received", "interview", "job_offer", "rejection", "unclear", "undelivered"
]  # fmt: skip
# How far a sent application got. Only the student decides that, and never the program.
Stage = Literal["interview", "job_offer", "rejection"]
# The student found it in Gmail, after the program had lost track of it.
EventDetail = MailProblem | ReplyKind | Literal["in_sent", "in_drafts"]


# Whether the student may apply, whatever the score is. 'conditional': something has to be asked or
# agreed on first. 'unknown': the listing does not say enough.
Eligibility = Literal["eligible", "conditional", "not_eligible", "unknown"]


class Decision(BaseModel):
    keep: bool
    score: int  # how well the student's skills fit, less the points of a long trip
    # Something stated in the listing rules it out, not just a low score.
    has_conflict: bool = False
    # The AI has read it, but only the fixed rules object. They drop nothing for good.
    is_doubtful: bool = False
    # Made from keywords. Good enough to offer a listing, not to drop one for good.
    by_rules: bool = False
    commute_minutes: int | None = None
    commute_is_exact: bool = False
    # Decisions of older versions do not have what follows.
    campus_minutes: int | None = None  # from the university, to the same place
    commute_points: int | None = None  # what a long trip took off the score
    office: tuple[float, float] | None = None
    workplace: Workplace | None = None
    office_days: int | None = None
    pros: list[str] = []
    cons: list[str] = []
    eligibility: Eligibility | None = None
    # Which state of the profile this was judged with. Decisions of older versions do not say.
    profile_key: str | None = None


# Why a source could not be read. 'refused': the site does not want programs now. 'forbidden': its
# robots.txt says so. 'changed': it answered with something that this program does not understand.
# 'partial': some of its listings are missing.
SourceProblem = Literal[
    "unreachable", "refused", "forbidden", "missing", "changed", "partial", "settings"
]
SearchOrigin = Literal["daily", "panel"]
# 'offline': no source at all could be read. 'failed': a mistake in the program.
SearchStage = Literal["timetable", "sources", "judging", "done", "offline", "failed"]
_AT_WORK: tuple[SearchStage, ...] = ("timetable", "sources", "judging")
# Every step of a search says that it goes on. After this long, the program was closed in between.
_LONGEST_SILENCE = timedelta(minutes=5)


class Reading(BaseModel):
    """How one company page or service was read."""

    model_config = ConfigDict(frozen=True)

    provider: str  # as in Job.source, for example 'greenhouse'
    name: str  # the company, or the service itself
    listings: int = 0  # internships in a suitable place, before anything is compared
    problem: SourceProblem | None = None


class SearchProgress(BaseModel):
    """Kept in the database, so that every program that uses it sees the same search."""

    token: str
    origin: SearchOrigin
    started_at: datetime
    updated_at: datetime
    stage: SearchStage = "timetable"
    total: int = 0  # sources
    readings: list[Reading] = []

    def is_running(self, now: datetime) -> bool:
        return self.stage in _AT_WORK and now - self.updated_at < _LONGEST_SILENCE
