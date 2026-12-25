"""Reads listings and writes letters with fixed rules: free, on this computer, without any account.

This module never loads the AI library, so the dashboard may use it.
"""

import re
from typing import Protocol

from .errors import AssistantError
from .models import Assessment, Job, LanguageNeed, Letter
from .profile import Profile
from .requirements import read
from .skills import keywords
from .texts import Texts


class Assistant(Protocol):
    def assess(self, job: Job, profile: Profile) -> Assessment: ...

    def recall(self, job: Job, profile: Profile) -> Assessment | None:
        """What `assess` would return, if that is known and still up to date. Costs nothing."""

    def write_letter(
        self,
        job: Job,
        profile: Profile,
        language: str,
        previous: Letter | None = None,
        request: str = "",
    ) -> Letter: ...


# 'ul. Prosta 51' and 'Plac Unii 1', or 'Warsaw, Poland (Prosta 51)'.
_NUMBERED = r"[A-ZŁŚŻŹĆÓ][\w .]{2,40}?\s\d+\w?\b"
_ADDRESS = re.compile(
    rf"\b(?:ul\.?|ulica|al\.|[Aa]lej[ea]|pl\.|[Pp]lac|[Rr]ondo)\s*{_NUMBERED}|"
    rf"\bWars(?:aw|zawa)\b[^\n(]{{0,20}}\((?P<street>(?!Floor|Level|Building|Room|Phase|Piętro)"
    rf"{_NUMBERED})\)"
)


def office_address(description: str) -> str | None:
    found = _ADDRESS.search(description)
    return (found["street"] or found.group()) if found else None


class RuleAssistant:
    """Works without any AI account: keyword matching and a fixed letter."""

    def assess(self, job: Job, profile: Profile) -> Assessment:
        found = keywords(job, profile)
        stated = read(job)
        return Assessment(
            is_internship=True,
            skill_match=found.score,
            listing_language="pl" if re.search(r"[ąęłńśźż]", job.description) else "en",
            required_languages=[
                LanguageNeed(code=one.value.code, level=one.value.level)
                for one in stated.languages
                if one.value.level and not one.is_optional
            ],
            weekly_hours=stated.weekly_hours.value if stated.weekly_hours else None,
            runs_during_term=None if stated.season is None else stated.season == "term",
            office_address=office_address(job.description),
            reasons_for=found.reasons_for(),
            reasons_against=found.reasons_against(Texts(profile.message_language)),
        )

    def recall(self, job: Job, profile: Profile) -> Assessment | None:
        """Nothing: keywords are no answer from the AI, and reading again is free."""
        return None

    def write_letter(
        self,
        job: Job,
        profile: Profile,
        language: str,
        previous: Letter | None = None,
        request: str = "",
    ) -> Letter:
        if previous:
            raise AssistantError("changing a letter needs Claude (AI_MODE=economy in .env)")
        matching = keywords(job, profile).skills or profile.skills
        education = profile.education
        if language == "pl":
            return self._polish_letter(job, profile, ", ".join(matching[:4]))
        project = (
            f" One of my projects is {profile.projects[0].name}: {profile.projects[0].description}"
            if profile.projects
            else ""
        )
        company = f" at {job.company}" if job.company else ""
        return Letter(
            subject=f"Application: {job.title}",
            body=(
                f"Hello,\n\nI am a year {education.year} {education.degree} student at "
                f"{education.university}, and I would like to apply for the {job.title} "
                f"position{company}.\n\nI work with {', '.join(matching[:4])}.{project}\n\n"
                "My CV is attached. I would be glad to talk about the role."
            ),
        )

    @staticmethod
    def _polish_letter(job: Job, profile: Profile, skills: str) -> Letter:
        education = profile.education
        project = (
            f" Jeden z moich projektów to {profile.projects[0].name}: "
            f"{profile.projects[0].description}"
            if profile.projects
            else ""
        )
        company = f" w {job.company}" if job.company else ""
        return Letter(
            subject=f"Aplikacja: {job.title}",
            body=(
                f"Dzień dobry,\n\nstudiuję na {education.year}. roku kierunku {education.degree} "
                f"({education.university}) i chcę aplikować na stanowisko {job.title}{company}."
                f"\n\nPracuję z: {skills}.{project}\n\n"
                "W załączniku przesyłam CV. Chętnie opowiem więcej podczas rozmowy."
            ),
        )
