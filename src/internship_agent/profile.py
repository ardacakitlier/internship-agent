"""The student's own details, kept in private/profile.yaml and never committed."""

import hashlib
import json
import re
from datetime import time
from pathlib import Path
from typing import Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
)

from .models import CEFR_ORDER, Cefr, SkillLevel

Weekday = Literal["mon", "tue", "wed", "thu", "fri"]
WEEKDAYS: tuple[Weekday, ...] = ("mon", "tue", "wed", "thu", "fri")

_BLOCK = re.compile(r"^(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})(?:\s+(.+))?$")


def _clock(text: str) -> time:
    hour, minute = text.split(":")
    return time(int(hour), int(minute))


class StrictModel(BaseModel):
    """Rejects unknown keys, so a typo in the YAML is reported instead of ignored."""

    model_config = ConfigDict(extra="forbid")


class BusyBlock(StrictModel):
    start: time
    end: time
    label: str = ""

    @classmethod
    def parse(cls, text: str) -> "BusyBlock":
        """Read '08:00-14:00 university'."""
        match = _BLOCK.match(text.strip())
        if not match:
            raise ValueError(f"expected 'HH:MM-HH:MM label', got {text!r}")
        start, end = (_clock(part) for part in match.group(1, 2))
        if end <= start:
            raise ValueError(f"{text!r} ends before it starts")
        return cls(start=start, end=end, label=match.group(3) or "")


class Education(StrictModel):
    university: str
    degree: str
    year: int
    graduation: str = ""


class Project(StrictModel):
    name: str
    description: str
    url: str = ""


class Place(StrictModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    @property
    def point(self) -> tuple[float, float]:
        return self.lat, self.lon


class Board(StrictModel):
    """A company career page that programs may read. `docs/sources.md` explains the tokens."""

    provider: Literal[
        "greenhouse", "ashby", "lever", "smartrecruiters", "workable",
        "amazon", "microsoft", "successfactors",
    ]  # fmt: skip
    token: str
    company: str

    @field_validator("token")
    @classmethod
    def _is_address(cls, token: str, info: ValidationInfo) -> str:
        is_site = info.data.get("provider") == "successfactors"
        if is_site and not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", token):
            raise ValueError("expected the address of the site, such as careers.example.com")
        return token


class Profile(StrictModel):
    name: str
    email: str
    phone: str = ""
    links: dict[str, str] = {}
    education: Education
    about: str = ""
    skills: list[str]
    skill_levels: dict[str, SkillLevel] = {}  # those of the skills that the student rated
    interests: list[str] = []
    projects: list[Project] = []
    languages: dict[str, Cefr]
    home: Place
    campus: Place | None = None  # the university: after classes, the trip starts there
    max_commute_minutes: int = 60
    accept_remote: bool = True
    weekly_busy: dict[Weekday, list[BusyBlock]] = {}
    work_start: time = time(8, 0)
    work_end: time = time(18, 0)
    cv_path: str = "private/cv.pdf"
    message_language: Literal["tr", "en"] = "tr"
    min_score: int = Field(default=60, ge=0, le=100)
    max_offers_per_day: int = Field(default=5, ge=1, le=20)
    extra_boards: list[Board] = []

    @field_validator("weekly_busy", mode="before")
    @classmethod
    def _parse_blocks(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        return {
            day: [BusyBlock.parse(b) if isinstance(b, str) else b for b in blocks or []]
            for day, blocks in value.items()
        }

    @field_validator("skill_levels")
    @classmethod
    def _as_in_skills(
        cls, levels: dict[str, SkillLevel], info: ValidationInfo
    ) -> dict[str, SkillLevel]:
        """Under the same spelling as in `skills`. A level of anything else is a typing mistake."""
        written = {skill.strip().casefold(): skill for skill in info.data.get("skills", [])}
        if any(name.strip().casefold() not in written for name in levels):
            raise ValueError("every name here has to stand in 'skills' too")
        return {written[name.strip().casefold()]: level for name, level in levels.items()}

    def language_level(self, code: str) -> int:
        """Position on the CEFR scale from 1 (A1) to 6 (C2), or 0 when not spoken."""
        level = self.languages.get(code.lower())
        return CEFR_ORDER.index(level) + 1 if level else 0

    def speaks(self, code: str, level: Cefr) -> bool:
        return self.language_level(code) > CEFR_ORDER.index(level)

    def judging_key(self) -> str:
        """Another key when the profile changed in a way that can change the view of a listing."""
        parts = self.model_dump(
            mode="json",
            include={
                "education", "about", "skills", "interests", "projects", "languages", "home",
                "max_commute_minutes", "weekly_busy", "work_start", "work_end", "min_score",
            },
            exclude={"weekly_busy": {"__all__": {"__all__": {"label"}}}},
        )  # fmt: skip
        if self.campus:  # Without one, the key stays as it was before there could be one.
            parts["campus"] = self.campus.model_dump()
        if self.skill_levels:  # The same.
            parts["skill_levels"] = self.skill_levels
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]

    def for_assistant(self) -> str:
        """What the AI model may see: no surname, contact details, home or timetable."""
        shared = self.model_dump(
            include={"education", "about", "skills", "interests", "projects", "languages"}
        )
        if self.skill_levels:  # Without any, answers that are stored already stay valid.
            shared["skill_levels"] = self.skill_levels
        shared["first_name"] = self.name.split()[0]
        return yaml.safe_dump(shared, allow_unicode=True, sort_keys=True)


def load_profile(path: Path) -> Profile:
    return Profile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def without_values(error: ValidationError | yaml.YAMLError | UnicodeDecodeError) -> str:
    """Where the profile is wrong, but not what it says: it holds the coordinates of home."""
    if isinstance(error, UnicodeDecodeError):
        return "UTF-8 olarak kaydet / save this file as UTF-8"
    if isinstance(error, ValidationError):
        return "\n".join(
            f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}"
            for problem in error.errors(include_input=False, include_url=False)
        )
    if isinstance(error, yaml.MarkedYAMLError) and error.problem_mark:
        return f"line {error.problem_mark.line + 1}: {error.problem}"
    return "no valid YAML"
