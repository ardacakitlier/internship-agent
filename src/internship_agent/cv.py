"""The student's CV, put together from what they wrote themselves.

Everything in it comes from `private/profile.yaml` and `private/cv.yaml`. For one listing, the same
content is put in another order, and projects that do not matter there can be left out. Nothing is
ever added or worded differently, so a CV cannot claim something that the student did not write.
What the student could improve is only advice. No AI sees any of this.
"""

import hashlib
import re
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Literal, NamedTuple

import yaml
from pydantic import BaseModel, ConfigDict

from .models import Job
from .profile import Profile
from .skills import Need, StudentSkills, words_for

LANGUAGES = {
    "ar": "Arabic", "az": "Azerbaijani", "be": "Belarusian", "cs": "Czech", "de": "German",
    "en": "English", "es": "Spanish", "fr": "French", "hi": "Hindi", "it": "Italian",
    "ja": "Japanese", "ko": "Korean", "nl": "Dutch", "pl": "Polish", "pt": "Portuguese",
    "ru": "Russian", "sk": "Slovak", "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian",
    "vi": "Vietnamese", "zh": "Chinese",
}  # fmt: skip


class _Written(BaseModel):
    """Rejects unknown keys, like the profile. A year may stand there without quotes."""

    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)


class Experience(_Written):
    role: str
    organisation: str = ""
    when: str = ""
    points: list[str] = []
    skills: list[str] = []


class ProjectDetails(_Written):
    """More about a project of the profile, found by its name, or another project."""

    name: str
    description: str = ""
    url: str = ""
    when: str = ""
    points: list[str] = []
    skills: list[str] = []


class CvDetails(_Written):
    """`private/cv.yaml`: what only a CV needs. Everything in it is optional."""

    title: str = ""
    summary: str = ""
    experience: list[Experience] = []
    projects: list[ProjectDetails] = []
    education: list[str] = []
    certificates: list[str] = []
    consent: str = ""


class Entry(BaseModel):
    """A job, a project or a degree."""

    title: str
    place: str = ""
    when: str = ""
    url: str = ""
    text: str = ""
    points: list[str] = []
    skills: list[str] = []

    @property
    def sentences(self) -> list[str]:
        """Where a technology can be named. The skills are a list, so 'Go' counts there too."""
        return [self.title, self.text, *self.points, ", ".join(self.skills)]


class Contact(BaseModel):
    kind: str  # 'email', 'phone', or the name of a link in the profile
    text: str
    url: str = ""


class CvDocument(BaseModel):
    """What stands in a CV, in the order in which it is read."""

    name: str
    title: str
    contact: list[Contact]
    summary: str
    education: Entry
    experience: list[Entry]
    projects: list[Entry]
    skills: list[str]
    languages: list[str]
    certificates: list[str]
    consent: str

    @property
    def entries(self) -> list[Entry]:
        return [*self.experience, *self.projects, self.education]

    @property
    def key(self) -> str:
        """The same for the same content."""
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def text(self) -> str:
        """Everything that can name a technology."""
        lines = [self.title, self.summary, ", ".join(self.skills), *self.certificates]
        return "\n".join([*lines, *(line for entry in self.entries for line in entry.sentences)])


def load_details(path: Path) -> CvDetails:
    """Without the file, the CV is made from the profile alone."""
    if not path.exists():
        return CvDetails()
    return CvDetails.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def _line(text: str) -> str:
    return " ".join(text.split())


def _lines(texts: Iterable[str]) -> list[str]:
    return [line for text in texts if (line := _line(text))]


def _link(address: str) -> str:
    """Only a web address becomes a link."""
    address = _line(address)
    if re.match(r"https?://\S+$", address):
        return address
    return f"https://{address}" if re.match(r"[\w-]+(\.[\w-]+)+(/\S*)?$", address) else ""


def short_address(address: str) -> str:
    return re.sub(r"^https?://(?:www\.)?|/$", "", _line(address))


def _sentence(text: str) -> str:
    """In a letter, a description follows a colon: 'a puzzle game'. Here it begins a line."""
    text = _line(text)
    return text if text[1:2].isupper() else text[:1].upper() + text[1:]


def _projects(profile: Profile, details: CvDetails) -> list[Entry]:
    """Those of cv.yaml first, in the order of the student."""
    others = list(profile.projects)  # two can have the same name
    entries = []
    for more in details.projects:
        name = more.name.casefold()
        project = next((one for one in others if one.name.casefold() == name), None)
        if project:
            others.remove(project)
        entries.append(
            Entry(
                title=_line(project.name if project else more.name),
                when=_line(more.when),
                url=_link(more.url or (project.url if project else "")),
                text=_sentence(more.description or (project.description if project else "")),
                points=_lines(more.points),
                skills=_lines(more.skills),
            )
        )
    entries += [
        Entry(title=_line(one.name), url=_link(one.url), text=_sentence(one.description))
        for one in others
    ]
    return entries


def _studies(profile: Profile) -> str:
    education = profile.education
    until = f", graduating in {education.graduation}" if education.graduation else ""
    return f"Year {education.year}{until}"


def compose(profile: Profile, details: CvDetails) -> CvDocument:
    contact = [Contact(kind="email", text=profile.email, url=f"mailto:{profile.email}")]
    if profile.phone:
        contact.append(Contact(kind="phone", text=_line(profile.phone)))
    contact += [
        Contact(kind=name, text=short_address(address), url=_link(address))
        for name, address in profile.links.items()
        if address
    ]
    return CvDocument(
        name=_line(profile.name),
        title=_line(details.title) or f"{_line(profile.education.degree)} student",
        contact=contact,
        summary=_line(details.summary or profile.about),
        education=Entry(
            title=_line(profile.education.degree),
            place=_line(profile.education.university),
            when=_studies(profile),
            points=_lines(details.education),
        ),
        experience=[
            Entry(
                title=_line(one.role),
                place=_line(one.organisation),
                when=_line(one.when),
                points=_lines(one.points),
                skills=_lines(one.skills),
            )
            for one in details.experience
        ],
        projects=_projects(profile, details),
        skills=list(dict.fromkeys(_lines(profile.skills))),
        languages=[
            f"{LANGUAGES.get(code.lower(), code.upper())} ({level})"
            for code, level in profile.languages.items()
        ],
        certificates=_lines(details.certificates),
        consent=_line(details.consent),
    )


def _matches(entry: Entry, needs: Sequence[Need], student: StudentSkills) -> tuple[int, int]:
    """How many of the required and of the optional needs an entry shows."""
    shown = student.shown_in(entry.sentences)
    met = [need.is_optional for need in needs if not shown.isdisjoint(need.options)]
    return met.count(False), met.count(True)


def tailor(document: CvDocument, needs: Sequence[Need], student: StudentSkills) -> CvDocument:
    """The same content, with what the listing asks for first. Jobs keep the student's order."""
    asked = [
        yours
        for need in needs  # the required ones come first
        for name in need.options
        if (yours := student.covering(name)) in document.skills
    ]
    return document.model_copy(
        update={
            "skills": list(dict.fromkeys([*asked, *document.skills])),
            "projects": sorted(
                document.projects,
                key=lambda entry: _matches(entry, needs, student),
                reverse=True,
            ),
        }
    )


class Fitted(NamedTuple):
    document: CvDocument
    left_out: list[str]  # titles of projects


def fit(
    document: CvDocument,
    needs: Sequence[Need],
    student: StudentSkills,
    pages_of: Callable[[CvDocument], int],
) -> Fitted:
    """Leaves out projects that show nothing the listing asks for, until it is one page."""
    left_out: list[str] = []
    while (
        len(document.projects) > 1
        and _matches(document.projects[-1], needs, student) == (0, 0)
        and pages_of(document) > 1
    ):
        left_out.append(document.projects[-1].title)
        document = document.model_copy(update={"projects": document.projects[:-1]})
    return Fitted(document, left_out)


# 'shown': a job or project shows it.      'listed': only the list of skills names it.
# 'other_word': the CV writes it in another way than the listing.
# 'implied': the student has it, but the CV does not name it.
# 'not_listed': a project shows it, and the profile does not list it.
# 'only_named': the title, the summary or a certificate names it, and the profile does not list it.
# 'missing': neither the profile nor the CV has it.
AdviceKind = Literal[
    "shown", "listed", "other_word", "implied", "not_listed", "only_named", "missing"
]


class Advice(NamedTuple):
    """What the CV says about one thing that the listing asks for."""

    kind: AdviceKind
    options: tuple[str, ...]
    is_optional: bool
    yours: str | None = None  # the skill, as the CV writes it
    listing_word: str | None = None  # only for 'other_word'
    where: tuple[str, ...] = ()  # the jobs and projects that show it


def advise(
    document: CvDocument, job: Job, needs: Sequence[Need], student: StudentSkills
) -> list[Advice]:
    in_cv = words_for(document.text(), student.unknown)
    in_listing = words_for(f"{job.title}\n{job.description}", student.unknown)
    shown = [(entry.title, student.shown_in(entry.sentences)) for entry in document.entries]
    named = student.shown_in([document.title, document.summary, *document.certificates])
    return [_advice(need, student, shown, named, in_cv, in_listing) for need in needs]


def _advice(
    need: Need,
    student: StudentSkills,
    shown: list[tuple[str, set[str]]],
    named_elsewhere: set[str],
    in_cv: dict[str, list[str]],
    in_listing: dict[str, list[str]],
) -> Advice:
    where = tuple(title for title, names in shown if not names.isdisjoint(need.options))
    advice = Advice("missing", need.options, need.is_optional, need.yours, where=where)
    if need.yours is None:
        if where:
            return advice._replace(kind="not_listed")
        is_named = not named_elsewhere.isdisjoint(need.options)
        return advice._replace(kind="only_named") if is_named else advice
    named = [name for name in need.options if name in in_cv]
    if not named:
        return advice._replace(kind="implied")
    for name in named:
        yours = [word.casefold() for word in in_cv[name]]
        theirs = in_listing.get(name, [])
        if not theirs or any(word.casefold() in own for word in theirs for own in yours):
            return advice._replace(kind="shown" if where else "listed")
    name = named[0]
    return advice._replace(
        kind="other_word", yours=in_cv[name][0], listing_word=in_listing[name][0]
    )


def not_in_profile(text: str, profile: Profile, about: Job | None = None) -> list[str]:
    """Technologies that a text names, although the student never mentioned them.

    For a letter, the title of the job and the company do not count: they are not claims.
    """
    if about:
        for phrase in filter(None, (about.title, about.company)):
            text = text.replace(phrase, " ")
    student = StudentSkills(profile.skills)
    told = student.shown_in(
        [
            profile.about,
            *profile.interests,
            *(f"{p.name}. {p.description}" for p in profile.projects),
        ]
    )
    named = student.names_in(re.split(r"(?<=[.!?])\s+|\n", text))
    return sorted(
        (name for name in named if student.covering(name) is None and name not in told),
        key=str.casefold,
    )
