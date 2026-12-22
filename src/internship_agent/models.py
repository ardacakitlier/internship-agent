"""Data that moves between the sources, the scorer and the chat."""

import hashlib
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .text import normalize

Cefr = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
CEFR_ORDER: tuple[Cefr, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")


class Job(BaseModel):
    source: str
    title: str
    url: str
    company: str = ""
    location: str = ""
    description: str = ""
    is_remote: bool = False
    posted_at: datetime | None = None
    lat: float | None = None
    lon: float | None = None

    @property
    def fingerprint(self) -> str:
        """Same company and title means the same job, whichever site it came from.

        Email alerts do not name the company reliably, so those fall back to the link.
        """
        if self.company:
            key = f"{normalize(self.company)}|{normalize(self.title)}"
        else:
            key = self.url.split("?")[0]
        return hashlib.sha256(key.encode()).hexdigest()[:16]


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


class Decision(BaseModel):
    keep: bool
    score: int
    commute_minutes: int | None = None
    commute_is_exact: bool = False
    pros: list[str] = []
    cons: list[str] = []
