"""Whether listing, company, position, letter and CV belong together, and whether an email is a way
to apply at all. Looked at twice: before the preview, and again when the student asks for the draft.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .application_method import Method, method_of
from .cv_files import ChosenCv
from .identity import company_key
from .models import Letter
from .profile import Profile
from .store import ListingState, StoredJob
from .text import normalize

# 'closed', 'expired' and 'unseen' are about the listing, as in `ListingState`.
# 'portal': the company takes applications only on its page.
# 'text_gone': its page shows no text now, so nobody can tell what this application is for.
Mismatch = Literal[
    "closed", "expired", "unseen", "portal", "text_gone", "other_cv", "other_company",
    "other_position", "unrelated_letter",
]  # fmt: skip
# The listing is open, and its letter can still go into the form on the company's page.
FOR_A_FORM: frozenset[Mismatch | None] = frozenset({"portal", "text_gone"})
_SHORTEST_NAME = 3


@dataclass(frozen=True)
class Checked:
    """A draft may be created only without a `mismatch`."""

    mismatch: Mismatch | None = None
    name: str = ""  # the other company or position that the letter names


def way_to_apply(stored: StoredJob) -> Method:
    """What the page of today says, not the one of yesterday."""
    return "unknown" if stored.is_text_gone else method_of(stored.job)


def check_listing(stored: StoredJob, listing: ListingState) -> Checked:
    """What can be known before a letter is written, which can cost money."""
    if listing != "listed":
        return Checked(mismatch=listing)
    if stored.is_text_gone:
        return Checked(mismatch="text_gone")
    return Checked(mismatch="portal" if way_to_apply(stored) == "portal" else None)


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
