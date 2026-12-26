"""Whether listing, company, recipient, letter and CV belong together. Looked at twice: before the
preview, and again when the student asks for the draft.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .cv_files import ChosenCv
from .identity import company_key
from .models import Letter
from .profile import Profile
from .recipient import find_recipient
from .store import ListingState, StoredJob
from .text import normalize

# 'closed', 'expired' and 'unseen' are about the listing, as in `ListingState`.
Mismatch = Literal[
    "closed", "expired", "unseen", "no_address", "other_cv", "other_company", "other_position",
    "unrelated_letter",
]  # fmt: skip
_SHORTEST_NAME = 3


@dataclass(frozen=True)
class Checked:
    """A draft may be created only for a `recipient`, and there is one only when all is right."""

    recipient: str | None = None
    source: str = ""  # the sentence of the listing that gives the recipient
    mismatch: Mismatch | None = None
    name: str = ""  # the other company or position that the letter names


def check_listing(stored: StoredJob, listing: ListingState) -> Checked:
    """What can be known before a letter is written, which can cost money."""
    if listing != "listed":
        return Checked(mismatch=listing)
    # Who takes applications says the page of today, not the one of yesterday.
    found = None if stored.is_text_gone else find_recipient(stored.job)
    return Checked(found.address, found.sentence) if found else Checked(mismatch="no_address")


def check_draft(
    stored: StoredJob,
    listing: ListingState,
    letter: Letter,
    cv: ChosenCv,
    profile: Profile,
    others: Iterable[tuple[str, str]],
) -> Checked:
    """`others` are the company and title of every other listing that is known."""
    checked = check_listing(stored, listing)
    if checked.mismatch:
        return checked
    if cv.version and cv.version.job_id not in {None, stored.id}:
        return Checked(mismatch="other_cv")
    return _check_letter(stored, letter, profile, list(others)) or checked


def _check_letter(
    stored: StoredJob, letter: Letter, profile: Profile, others: list[tuple[str, str]]
) -> Checked | None:
    job = stored.job
    text = f"{letter.subject}\n{letter.body}"
    words = _words(text)
    company, position = company_key(job.company), _words(job.title)
    names_position = _has(words, position)
    # A company can also be a skill, as Snowflake is. What the profile or the listing itself says
    # is no sign of a letter for somebody else.
    about = f"{job.model_dump_json()} {profile.model_dump_json()}"
    for other, title in others:
        key = company_key(other)
        if key != company:
            if len(other) >= _SHORTEST_NAME and _names(text, other) and not _names(about, other):
                return Checked(mismatch="other_company", name=other)
        elif not names_position and _has(words, _words(title)):
            return Checked(mismatch="other_position", name=title)
    if not names_position and not _has(words, company):
        return Checked(mismatch="unrelated_letter")
    return None


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", normalize(text)))


def _has(words: str, part: str) -> bool:
    return bool(part) and f" {part} " in f" {words} "


def _names(text: str, company: str) -> bool:
    """With its capitals: 'Visa' is a company, and 'visa' is not."""
    return company in text and bool(re.search(rf"(?<!\w){re.escape(company)}(?!\w)", text))
