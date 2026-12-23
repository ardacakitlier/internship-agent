"""Whether a program can read a CV: what an employer's software (ATS) would find in the PDF.

There is no score, because every ATS works differently and none of them publishes one. These are
only things that can be seen in the file, whoever made it.
"""

import io
import logging
import re
from collections.abc import Iterator
from typing import Literal, NamedTuple

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .cv import not_in_profile
from .profile import Profile
from .skills import StudentSkills, words_for
from .text import normalize

CheckName = Literal[
    "opens", "text", "letters", "contact", "headings", "length", "skills", "extra_skills"
]
CheckState = Literal["good", "warning", "problem"]

_MOST_PAGES = 10  # more is no CV, and would take long
_LEAST_TEXT = 100  # letters. Less means that the page is a picture
_MOST_STRANGE = 0.01  # share of letters that could not be read

# In the languages of the listings, and in Turkish. A heading is a short line of its own.
_HEADINGS = {
    "education": r"education|academic background|studies|edukacja|wyksztalcenie|egitim",
    "experience": r"(?:work |professional )?experience|employment(?: history)?|projects?"
    r"|(?:personal |selected )?projects|doswiadczenie(?: zawodowe)?|projekty|deneyim|projeler",
    "skills": r"(?:technical |key )?skills|technologies|tech stack|umiejetnosci|yetenekler"
    r"|beceriler",
}

# The library reports small mistakes in the file, which other programs forgive as well.
logging.getLogger("pypdf").setLevel(logging.ERROR)


class Check(NamedTuple):
    name: CheckName
    state: CheckState
    found: tuple[str, ...] = ()  # names of what is missing, and never a value from the profile


class PdfText(NamedTuple):
    text: str
    pages: int


def read_pdf(content: bytes) -> PdfText | None:
    """None when it cannot be opened: broken, locked with a password, or no PDF at all."""
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            return None
        pages = len(reader.pages)
        text = "\n".join(page.extract_text() for page in reader.pages[:_MOST_PAGES])
    except (PyPdfError, ValueError, KeyError, TypeError, IndexError, AttributeError,
            RecursionError, NotImplementedError, OSError, ImportError):  # fmt: skip
        # A damaged file fails in the library in many ways. For an ATS it is the same.
        return None
    return PdfText(text, pages) if pages else None


def check_cv(content: bytes, profile: Profile) -> list[Check]:
    pdf = read_pdf(content)
    if pdf is None:
        return [Check("opens", "problem")]
    if len(re.sub(r"\s", "", pdf.text)) < _LEAST_TEXT:
        return [Check("opens", "good"), Check("text", "problem")]
    return [Check("opens", "good"), Check("text", "good"), *_checks(pdf, profile)]


def _checks(pdf: PdfText, profile: Profile) -> Iterator[Check]:
    def check(name: CheckName, missing: list[str], state: CheckState = "warning") -> Check:
        return Check(name, state if missing else "good", tuple(missing))

    strange = len(re.findall(r"[\ufffd\ue000-\uf8ff]|\(cid:\d+\)", pdf.text))
    is_readable = strange <= _MOST_STRANGE * len(pdf.text)
    yield Check("letters", "good" if is_readable else "problem")
    yield check("contact", _missing_contact(pdf.text, profile), "problem")
    headings = {normalize(line).strip(" :.-") for line in pdf.text.splitlines()}
    yield check(
        "headings",
        [
            name
            for name, words in _HEADINGS.items()
            if not any(re.fullmatch(words, line) for line in headings)
        ],
    )
    yield Check("length", "good" if pdf.pages == 1 else "warning", (str(pdf.pages),))
    yield check("skills", _skills_left_out(pdf.text, profile))
    yield check("extra_skills", not_in_profile(pdf.text, profile))


def _missing_contact(text: str, profile: Profile) -> list[str]:
    """Without spaces, because a program may see some where a person sees none."""
    seen = re.sub(r"\s", "", normalize(text))
    digits = re.sub(r"\D", "", text)
    phone = re.sub(r"\D", "", profile.phone)
    has = {
        "name": re.sub(r"\s", "", normalize(profile.name)) in seen,
        "email": normalize(profile.email) in seen,
        # The country code is often left out.
        "phone": phone[-9:] in digits,
    }
    return [name for name, is_there in has.items() if not is_there]


def _skills_left_out(text: str, profile: Profile) -> list[str]:
    """Skills of the profile that the file does not name in any of the known ways."""
    student = StudentSkills(profile.skills)
    named = words_for(text, student.unknown)
    return student.not_among(named)
