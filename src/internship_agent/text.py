"""Small text helpers shared by the sources and filters."""

import html
import re
import unicodedata
from collections.abc import Callable, Iterator
from typing import NamedTuple

_BLOCK_TAGS = re.compile(r"</?(p|div|li|ul|ol|br|h[1-6]|tr|td)\b[^>]*>", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Polish listings nearly always include a data protection officer's address (IOD / RODO).
# Applications must never go there.
_NOT_FOR_APPLICATIONS = re.compile(
    r"^(iod|iodo|rodo|gdpr|dpo|privacy|dane|odo|daneosobowe|no-?reply|donotreply|"
    r"accommodations?|accessibility|support|help|press|abuse|legal)\b|"
    r"(iod|rodo|gdpr|privacy|ochronadanych|noreply|accommodation)",
    re.IGNORECASE,
)
_FOR_APPLICATIONS = re.compile(
    r"(^|[._+-])(praca|rekrutacj|karier|staz|praktyk|jobs?\b|career|recruit|talent|intern|hr\b)",
    re.IGNORECASE,
)


# Statements that are the same in every listing and say nothing about the job.
_LEGAL_NOTICE = re.compile(
    r"\bequal (?:employment )?opportunit(?:y|ies) employer|\b(?:without regard to|regardless of|"
    r"based (?:up)?on|on the basis of) (?:\w+, )?(?:race|gender|age)\b|"
    r"\b(?:reasonable|request(?: an)?|assistance or) accommodation|"
    r"\b(?:candidate|applicant) privacy (?:notice|policy|statement)|\brecruitment scams?\b|"
    r"\bprzetwarzani\w+ (?:\w+ ){0,2}danych osobowych|\badministrator\w* (?:\w+ )?danych osobowych"
)
# A line that may also say something about the job is never left out.
_ABOUT_THE_JOB = re.compile(
    r"\d|\b(?:interns?|internships?|students?|studen\w+|hours?|weeks?|week|part-time|full-time|hybrid|"
    r"remote|office|salary|paid|skills?|experience|degree|knowledge|fluent|english|polish|german|"
    r"godzin\w*|staz\w*|praktyk\w*|biur\w*|znajomosc\w*|angielsk\w*|polsk\w*)\b"
)

_OPTIONAL = re.compile(
    r"\b(?:nice[ -]to[ -]haves?|(?:a|is|big|strong|additional) plus|bonus|prefer(?:red|abl[ey])|"
    r"advantage\w*|asset|optional\w*|welcome|not (?:required|necessary|needed|mandatory)|"
    r"mile widzian\w*|atut\w*|plusem|preferowan\w*|nie wymaga\w*|"
    r"nie (?:jest|sa) (?:wymagan|konieczn)\w*)\b"
)
_REQUIRED = re.compile(r"\b(?:require\w*|must[ -]haves?|wymaga\w*|oczekuj\w*|oczekiwan\w*)\b")
_CLAUSE_END = re.compile(r",\s+|\s+(?:but|ale)\s+", re.IGNORECASE)
_LONGEST_HEADING = 40
# 'min. 20 h', 'np. Python', 'w j. polskim' and '3. roku' go on after the full stop.
_GOES_ON = "".join(rf"(?<!\b{word})" for word in ("min", "max", "maks", r"e\.g", "np", "j", "godz"))
_SENTENCE_END = re.compile(rf"[\n;]|{_GOES_ON}\.\s(?!rok)", re.IGNORECASE)


def normalize(text: str) -> str:
    """Lowercase without accents, so 'Staż' and 'staz' compare equal."""
    text = text.casefold()
    if not text.isascii():  # the slow part, and most English lines do not need it
        decomposed = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("ı", "i"))
        text = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(text.split())


def html_to_text(markup: str) -> str:
    text = _TAGS.sub("", _BLOCK_TAGS.sub("\n", markup))
    lines = (" ".join(line.split()) for line in html.unescape(text).splitlines())
    return "\n".join(line for line in lines if line)


class Sentence(NamedTuple):
    words: str
    is_optional: bool  # only about what would be nice to have
    is_in_wishes: bool  # because the heading above says so, and not only the sentence itself


def sentences(description: str, names_something: Callable[[str], bool]) -> Iterator[Sentence]:
    """Every sentence or line, and whether it is only about what would be nice to have.

    'What would be a plus' is a heading and says so about the lines below. 'Docker is a plus' names
    something, and only speaks for itself.
    """
    is_optional_part = False
    for line in _SENTENCE_END.split(description):
        for sentence in _clauses(line):
            text = normalize(sentence)
            is_optional, is_short = bool(_OPTIONAL.search(text)), len(text) < _LONGEST_HEADING
            if text.endswith(":") or (is_optional and is_short and not names_something(sentence)):
                is_optional_part = is_optional and is_short
            elif is_short and _demands(text):
                is_optional_part = False
            yield Sentence(sentence, is_optional_part or is_optional, is_optional_part)


def names_a_wish(text: str) -> re.Match[str] | None:
    """The first word that says 'this would be nice to have', in a normalized text."""
    return _OPTIONAL.search(text)


def _demands(text: str) -> bool:
    return bool(_REQUIRED.search(_OPTIONAL.sub("", text)))  # 'not required' is no demand


def _clauses(sentence: str) -> list[str]:
    """'Python is required, Docker is a plus' says two things. Most sentences say one."""
    text = normalize(sentence)
    if not (_OPTIONAL.search(text) and _demands(text)):
        return [sentence]
    clauses: list[list[str]] = [[]]
    for part in _CLAUSE_END.split(sentence):
        clauses[-1].append(part)
        text = normalize(part)
        if _OPTIONAL.search(text) or _demands(text):
            clauses.append([])
    if rest := clauses.pop():
        clauses[-1] += rest  # 'nice to have: Docker, AWS'
    return [", ".join(clause) for clause in clauses]


def without_legal_notices(text: str) -> str:
    """Leave out whole lines about equal opportunity and data protection.

    Only for the copy that is sent to the AI. Everything else, however long, is kept.
    """

    def is_notice(line: str) -> bool:
        plain = normalize(line)
        return bool(_LEGAL_NOTICE.search(plain)) and not _ABOUT_THE_JOB.search(plain)

    return "\n".join(line for line in text.splitlines() if not is_notice(line))


def find_application_email(text: str) -> str | None:
    """The address to apply to, or None when the listing does not clearly give one."""
    found: set[str] = {match.rstrip(".").lower() for match in _EMAIL.findall(text)}
    candidates = sorted(e for e in found if not _NOT_FOR_APPLICATIONS.search(e.split("@")[0]))
    preferred = [e for e in candidates if _FOR_APPLICATIONS.search(e.split("@")[0])]
    if preferred:
        return preferred[0]
    return candidates[0] if len(candidates) == 1 else None
