"""Whether a program can read a CV: what an employer's software (ATS) would find in the PDF.

There is no score, because every ATS works differently and none of them publishes one. These are
only things that can be seen in the file, whoever made it.
"""

import io
import logging
import re
from collections.abc import Iterator
from typing import Literal, NamedTuple
from urllib.parse import unquote

from pypdf import PageObject, PdfReader
from pypdf.errors import PyPdfError

from .cv import not_in_profile
from .profile import Profile
from .skills import StudentSkills, words_for
from .text import normalize

CheckName = Literal[
    "opens", "text", "letters", "contact", "headings", "length", "skills", "extra_skills"
]
CheckState = Literal["good", "warning", "problem"]
# 'other_email': another address stands in the file or behind a link, beside the right one.
ContactPart = Literal["name", "email", "phone", "other_email"]

_MOST_PAGES = 10  # more is no CV, and would take long
_LEAST_TEXT = 100  # letters. Less means that the page is a picture
_MOST_STRANGE = 0.01  # share of letters that could not be read
_EMAIL = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")
_SHORTEST_PHONE = 7  # digits
_BETWEEN = r"[ ().\-/\u2010-\u2015]{0,3}"  # the digits of a phone number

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
    links: tuple[str, ...] = ()  # addresses behind the words, as in 'mailto:'


def read_pdf(content: bytes) -> PdfText | None:
    """None when it cannot be opened: broken, locked with a password, or no PDF at all."""
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            return None
        pages = len(reader.pages)
        text = "\n".join(page.extract_text() for page in reader.pages[:_MOST_PAGES])
        links = tuple(link for page in reader.pages[:_MOST_PAGES] for link in _links_on(page))
    except (PyPdfError, ValueError, KeyError, TypeError, IndexError, AttributeError,
            RecursionError, NotImplementedError, OSError, ImportError):  # fmt: skip
        # A damaged file fails in the library in many ways. For an ATS it is the same.
        return None
    return PdfText(text, pages, links) if pages else None


def _links_on(page: PageObject) -> Iterator[str]:
    for note in page.annotations or ():
        action = note.get_object().get("/A")
        address = action.get_object().get("/URI") if action else None
        if address:
            yield str(address.get_object())


def contact_problem(content: bytes, profile: Profile) -> Check | None:
    """What keeps a CV out of an application: nobody can read it, or it names another address,
    phone or student than the email that it goes with.
    """
    pdf = read_pdf(content)
    if pdf is None:
        return Check("opens", "problem")
    if len(re.sub(r"\s", "", pdf.text)) < _LEAST_TEXT:
        return Check("text", "problem")
    wrong = tuple(wrong_contact(pdf, profile))
    return Check("contact", "problem", wrong) if wrong else None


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
    yield check("contact", list(wrong_contact(pdf, profile)), "problem")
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


def wrong_contact(pdf: PdfText, profile: Profile) -> Iterator[ContactPart]:
    """What in the CV does not fit the profile. Only the names of the parts, never a value.

    Whole details are compared: 'old.alex@example.com' is not 'alex@example.com'.
    """
    text = "\n".join(normalize(line) for line in pdf.text.splitlines())
    own = _whole(profile.email, more="@.+%-")
    if not _whole(profile.name).search(text):
        yield "name"
    if not own.search(text):
        yield "email"
    if not _has_phone(text, profile.phone):
        yield "phone"
    mailto = [unquote(link[7:]) for link in pdf.links if link.lower().startswith("mailto:")]
    if _EMAIL.search(own.sub(" ", "\n".join([text, *map(normalize, mailto)]))):
        yield "other_email"


def _whole(detail: str, more: str = "") -> re.Pattern[str]:
    """A program may see spaces where a person sees none, so they may stand anywhere in it.

    `more` are signs that would make a longer detail of it, besides letters and digits.
    """
    letters = r"\s*".join(re.escape(letter) for letter in normalize(detail) if letter != " ")
    return re.compile(rf"(?<![\w{more}]){letters}(?![\w@-]|\.\w)")


def _has_phone(text: str, phone: str) -> bool:
    """With any signs between the digits, and also without the country code. A profile without a
    phone number asks for none.
    """
    digits, is_complete = re.sub(r"\D", "", phone), phone.strip().startswith(("+", "00"))
    digits = digits.removeprefix("00")
    for left_out in range(4):  # digits of a country code
        part = digits[left_out:]
        if not digits or (left_out and (not is_complete or len(part) < _SHORTEST_PHONE)):
            break
        number = _BETWEEN.join(part)
        for match in re.finditer(rf"(?<!\d)(?:0{{1,2}}{_BETWEEN})?{number}(?!\d)", text):
            before = re.search(rf"(\+|\b00)?\d+{_BETWEEN}$", text[: match.start()])
            # Digits in front belong to it, unless they are a country code that the profile lacks.
            if not before or (before[1] and not is_complete):
                return True
    return not digits


def _skills_left_out(text: str, profile: Profile) -> list[str]:
    """Skills of the profile that the file does not name in any of the known ways."""
    student = StudentSkills(profile.skills)
    named = words_for(text, student.unknown)
    return student.not_among(named)
