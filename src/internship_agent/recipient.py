"""The address that an application may go to: only one that the company itself gives for that.

Nothing is guessed. With any doubt there is no address, and the student gets the listing's own page.
Being wrong here would hand a CV to a stranger, so all of these have to hold:

1. The text comes from the company's own page, not from a search engine or an alert email.
2. One sentence asks for applications at this address, and no sentence says something else about it.
3. The address belongs to the company: its name is in the domain.
4. It is the only address for which that is true.
"""

import re

from .identity import FIRST_PARTY, company_key
from .models import Job
from .text import normalize

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# A letter of another alphabet can look like a Latin one, so nothing may touch the address.
_TOUCHES_START = re.compile(r"[\w@.%+-]$")
_TOUCHES_END = re.compile(r"[\w@%+-]|\.\w")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")

# Polish listings nearly always include a data protection officer's address (IOD / RODO).
# Applications must never go there.
_NOT_FOR_APPLICATIONS = re.compile(
    r"^(iod|iodo|rodo|gdpr|dpo|privacy|dane|odo|daneosobowe|no-?reply|donotreply|"
    r"accommodations?|accessibility|support|help|press|abuse|legal|security|sales)\b|"
    r"(iod|rodo|gdpr|privacy|ochronadanych|noreply|accommodation)",
    re.IGNORECASE,
)
# The patterns below read normalized text, with '@' in place of every address.
_PAPERS = (
    r"\b(?:cvs?|resumes?|applications?|cover letters?|documents|zgloszen\w*|aplikacj\w*|"
    r"dokument\w*|zyciorys\w*|list\w* motywacyjn\w*|kandydatur\w*)\b"
)
_HAND_IN = (
    r"\b(?:send|submit|e-?mail|forward|wysl(?:ij|a[cn])\w*|wysyla[cjn]\w*|przesl(?:ij|a[cn])\w*|"
    r"przesyla[cjn]\w*|kier(?:uj|owa[cn])\w*|sklada[cjn]\w*)\b"
)
_APPLY = r"\b(?:apply|aplikuj\w*|aplikowac)\b"
# The last one is a line such as 'Applications: jobs@…'. The address alone asks for nothing.
_ASKS = re.compile(rf"{_APPLY}|(?=.*{_PAPERS}).*{_HAND_IN}|^\W*{_PAPERS}(?: \w+){{0,2}}\W*$")
_REFUSES = r"\b(?:not|never|no longer|cannot|don'?t|won'?t|unable|nie)\b"
# 'If you send your CV to jobs@…, it is deleted', 'for an accommodation, email …'
_SAYS_SOMETHING_ELSE = re.compile(
    rf"{_REFUSES}|\b(?:ignor\w*|delet\w*|discard\w*|disregard\w*|instead|usuwa\w*|"
    r"questions?|pytan\w*|enquir\w*|inquir\w*|referr\w*|employees?|pracowni\w*|"
    r"accommodat\w*|adjustment\w*|disabilit\w*|accessib\w*|niepelnosprawn\w*|"
    r"(?:terms|rules|conditions|restrictions) (?:may )?apply|"
    r"privacy|data protection|fraud\w*|scam\w*|phishing|agenc(?:y|ies)|agencj\w*|unsolicited)\b|"
    r"\b(?:from|z adres\w*)(?:\W+\w+){0,2}\W*@"  # 'our recruiters only write from jobs@…'
)
# 'We cannot accept applications by email', wherever that stands
_NO_EMAILS = re.compile(
    rf"(?=.*{_REFUSES})(?=.*(?:{_APPLY}|{_PAPERS})).*\b(?:"
    r"(?:by|via|through|per|droga|przez) (?:(?:e-?)?mail\w*|elektroniczn\w*)|"
    r"(?:e-?)?mail(?:ed|em|owo|ow[aey]\w*)|e-?mail (?:applications?|cvs?|resumes?))\b"
)
# As in 'acme.com.pl', where the name stands one place further to the left.
_SHARED_ENDINGS = frozenset({"com", "co", "org", "net", "edu", "gov", "ac"})
_SHORTEST_BEGINNING = 4


def application_address(job: Job) -> str | None:
    if job.source not in FIRST_PARTY or not company_key(job.company):
        return None
    asked: set[str] = set()
    doubted: set[str] = set()
    before = ""
    for sentence in _sentences(job.description):
        words = normalize(_EMAIL.sub(" @ ", sentence))
        if _NO_EMAILS.search(words):
            return None
        if not re.search(r"[a-z]", words):
            words = normalize(before)  # 'Send your CV to:' and then only the address
        for match in _EMAIL.finditer(sentence):
            address = match.group().rstrip(".").lower()
            if _is_part_of_more(sentence, match) or _SAYS_SOMETHING_ELSE.search(words):
                doubted.add(address)
            elif _ASKS.search(words):
                asked.add(address)
        before = sentence
    found = {one for one in asked - doubted if _may_go_to(one, job.company)}
    return found.pop() if len(found) == 1 else None


def _sentences(text: str) -> list[str]:
    parts = (part for line in text.splitlines() for part in _SENTENCE_END.split(line))
    return [part for part in parts if part.strip()]


def _is_part_of_more(sentence: str, match: re.Match[str]) -> bool:
    before, after = sentence[: match.start()], sentence[match.end() :]
    return bool(_TOUCHES_START.search(before) or _TOUCHES_END.match(after))


def _may_go_to(address: str, company: str) -> bool:
    local, _, domain = address.partition("@")
    return not _NOT_FOR_APPLICATIONS.search(local) and _is_of(domain, company)


def _is_of(domain: str, company: str) -> bool:
    """'jobs.acme.com.pl' is of 'Acme Robotics Sp. z o.o.', and 'acme.example.com' is not."""
    *labels, ending = domain.split(".")
    if len(labels) > 1 and len(ending) == 2 and labels[-1] in _SHARED_ENDINGS:
        labels.pop()
    name = labels[-1].replace("-", "")
    words = company_key(company).split()
    beginnings = ["".join(words[:count]) for count in range(1, len(words) + 1)]
    return name == beginnings[-1] or (len(name) >= _SHORTEST_BEGINNING and name in beginnings)
