"""How a company takes applications, as far as its listing says so: by email, or only on its page.

This never names an address, and no part of the program does. A draft has no recipient: the student
looks the address up in the official listing and types it into Gmail. So a mistake here cannot send
a CV to a stranger. It decides what the student is told, and that no email is prepared for a company
that takes applications only on its page.

In doubt the answer is 'unknown', and then the student is told to look at the listing first.
"""

import re
from collections.abc import Iterator
from typing import Literal

from .identity import FIRST_PARTY
from .models import Job
from .text import normalize

# 'portal': only on the company's own page. 'unknown': not said, or said once so and once otherwise.
Method = Literal["email", "portal", "unknown"]

_ADDRESS = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
# A sentence is short. Text without an end could keep the patterns busy for minutes.
_LONGEST_SENTENCE = 400
_SIGNS = str.maketrans({"’": "'", "‘": "'", "`": "'"})
_DASHES = re.compile(r"[\u2010-\u2015\u2212\u2192]")  # and an arrow


def _any(words: str) -> str:
    """Any of these words, as a whole word. '_' stands for a space."""
    return rf"\b(?:{'|'.join(words.split())})\b".replace("_", " ")


_NEAR = r"(?:[^\w@]+\w[\w'-]*){0,10}?[^\w@]+"  # up to ten words in between, and no address
_PAPER = _any(
    r"cvs? resumes? curriculum_vitae applications? (?:cover|motivation(?:al)?)_letters? "
    r"zgloszen\w* aplikacj\w* zyciorys\w* list\w*_motywacyjn\w* dokument\w*"
)
_HAND_IN = _any(
    r"send sent submit(?:ted)? e-?mail(?:ed|ing)? mail forward share drop address(?:ed)? "
    r"upload(?:ed)? direct(?:ed)? sending complete accept(?:ed)? consider(?:ed)? received? "
    r"look_forward czekamy "
    r"(?:wy|prze|pode|na)?slij(?:cie)? (?:wy|prze|na)?sla[cn]\w* (?:wy|prze|nad)syla\w* "
    r"wysylajac (?:s|z)klada\w* zloz\w* kier(?:uj|owa[cn])\w* przyjmuj\w* rozpatr\w*"
)
_APPLY = _any(r"apply applying aplikuj(?:cie)? aplikowac")
_WRITE = _any(r"e-?mail write contact (?:na)?pisz")
_REQUESTS = [
    re.compile(pattern)
    for pattern in (
        rf"{_HAND_IN}{_NEAR}{_PAPER}{_NEAR}@",  # 'send your CV to …'
        rf"{_PAPER}{_NEAR}{_HAND_IN}{_NEAR}@",  # 'applications should be sent to …'
        rf"{_APPLY}{_NEAR}@",  # 'apply by email: …', 'to apply, write to …'
        rf"{_WRITE}{_NEAR}@{_NEAR}(?:{_PAPER}|{_APPLY})",  # 'email … with your CV'
        rf"^\W*(?:\w+\W+){{0,3}}?{_PAPER}[^@]{{0,30}}?[:>-]\W*@",  # 'Applications: …'
        rf"(?:{_PAPER}|{_APPLY}){_NEAR}{_any('by via through droga')}\W+(?:e-?mail|elektroniczn)",
    )
]
# About something else than an application now: a question, an adjustment, what became of one.
_SOMETHING_ELSE = re.compile(
    r"\b(?:questions?|pytan\w*|enquir\w*|inquir\w*|doubts?|help|pomoc\w*|assistance|support|"
    r"feedback|informacj\w*|information|details|learn|know more|accommodat\w*|adjustment\w*|"
    r"disabilit\w*|niepelnosprawn\w*|udogodnien\w*|referr\w*|privacy|data protection|"
    r"dan(?:e|ych)|rodo|gdpr|status|number|withdraw\w*|usun\w*|update your|problem\w*|"
    r"troubl\w*|difficult\w*)\b"
)
# In front of the address: what the company does with an application, or what comes later.
_NO_REQUEST = re.compile(
    r"\b(?:we (?!would|look|want|are|offer)|they|will|recruiters?|if you (?:send|sent|applied)|"
    r"after|po|before|or contact)\b"
)
_CLAUSE_END = re.compile(r"[,;.()@]|\b(?:and|i|oraz)\b")
_REFUSES = re.compile(
    r"\b(?:not|never|no longer|cannot|dont|wont|unable|avoid|refrain|neither|nor|nie|ani)\b|n't\b|"
    r"\b(?:ignor\w*|delet\w*|discard\w*|disregard\w*|reject\w*)\b"
)
# These hold nobody back: 'don't hesitate to send', 'a cover letter is not required'
_ENCOURAGES = re.compile(
    r"\b(?:do not|don't|dont|nie) (?:hesitate|wait|worry|be shy|delay|czekaj\w*|zwlekaj\w*|"
    r"wahaj\w*)|\b(?:not|nie) (?:strictly )?(?:required|necessary|needed|mandatory|wymagan\w*|"
    r"konieczn\w*|potrzebn\w*)"
)
# With a refusal in the same sentence: 'We cannot accept applications by email'
_BY_EMAIL = re.compile(
    r"\b(?:by|via|through|per|droga|przez) (?:\w+ (?:or|and|nor|lub|ani|i) )?"
    r"(?:(?:e-?)?mail\w*|elektroniczn\w*)|"
    r"\b(?:(?:e-?)?mail(?:ed|em|owo|ow[aey]\w*)|e-?mail (?:applications?|cvs?|resumes?))\b"
)
_NO_EMAILS = re.compile(
    r"\b(?:do not|don't|dont|never) (?:\w+ ){0,2}e-?mails?\b[^@]*\b(?:cv|resume|application)"
)

_BY = _any("through via on using at in by over przez poprzez na w za_pomoca za_posrednictwem")
# 'On site' is in the office.
_PAGE = _any(
    r"portals? web_?sites? (?<!on_)sites? web_?pages? pages? forms? platforms? ats workday "
    r"linkedin online on-line https?\S* www\S* stron\w* formularz\w* serwis\w* system\w* "
    r"platform\w* przycisk\w* internet\w* buttons? (?:this|the|following|below)_link "
    r"ponizsz\w*_link\w*"
)
_ONLINE = _any("online on-line https?")
_FEW = r"(?:[^\w@]+\w[\w'-]*){0,6}?[^\w@]+"
# When, for what and how: 'apply now for this position exclusively …'
_WHEN = _any(
    r"now today here directly just only please also for this the a an our position role job "
    r"internship placement juz dzis teraz tylko jedynie mozna nalezy trzeba prosimy na to staz\w* "
    r"praktyk\w* stanowisk\w* ofert\w* \w+ly \w+nie"
)
# Listings for software say 'build applications on our platform' and 'apply what you learn in real
# systems' as well. So 'apply' has to stand alone or before 'for', and papers need a verb.
_ON_A_PAGE = re.compile(
    rf"{_APPLY}(?:(?:[^\w@?!]+{_WHEN}){{0,6}}[^\w@?!]+|[^\w@?!]+(?:for|to|na|do|with|z)\b{_FEW})"
    rf"(?:{_BY}{_FEW}{_PAGE}|{_ONLINE}|www\.)|"
    rf"{_HAND_IN}{_FEW}{_PAPER}{_FEW}(?:{_BY}{_FEW}{_PAGE}|{_ONLINE})|"
    rf"{_PAPER}{_FEW}{_HAND_IN}{_FEW}(?:{_BY}{_FEW}{_PAGE}|{_ONLINE})|"
    rf"^[^\w@]*{_PAPER}[^\w@]+(?:\w+[^\w@]+)?{_any('through via przez poprzez')}{_FEW}{_PAGE}|"
    rf"{_ONLINE} {_PAPER}{_FEW}{_HAND_IN}|"
    rf"\b(?:click|press|hit|klik\w*)\b{_FEW}{_any('apply aplikuj button przycisk\\w*')}|"
    rf"{_any('fill complete wypeln\\w*')}{_FEW}{_any('form formularz\\w*')}"
)
_ONLY = re.compile(_any("only exclusively solely must tylko wylacznie jedynie musi musza"))
# 'You can also …'. A bare 'also' can mean 'you have to do that as well'.
_OR_ELSE = re.compile(
    r"\b(?:alternatively|(?:can|may|could) also|moz(?:na|esz|ecie) (?:tez|takze|rowniez)|"
    r"ewentualnie|alternatywnie|or|lub|albo)\b"
)


def method_of(job: Job) -> Method:
    """An email only when the company's own page asks for one: a copy elsewhere can say anything."""
    asks_by_email = asks_on_a_page = is_choice = False
    for words in _sentences(job.description):
        page = _ON_A_PAGE.search(words)
        # 'If you need an adjustment, complete this form' asks for no application.
        is_on_a_page = bool(page and not _SOMETHING_ELSE.search(words[: page.end()]))
        if _rules_out_email(words) or (is_on_a_page and _ONLY.search(words)):
            return "portal"
        is_by_email = _asks_by_email(words)
        asks_by_email |= is_by_email
        asks_on_a_page |= is_on_a_page
        is_choice |= (is_by_email or is_on_a_page) and bool(_OR_ELSE.search(words))
    if asks_by_email and (is_choice or not asks_on_a_page):
        return "email" if job.source in FIRST_PARTY else "unknown"
    return "portal" if asks_on_a_page and not asks_by_email else "unknown"


def _sentences(text: str) -> Iterator[str]:
    """In small letters, with '@' for every address, and with the question or label in front."""
    before = ""
    for line in text.splitlines():
        for part in _SENTENCE_END.split(line):
            words = _plain(_ADDRESS.sub(" @ ", part[:_LONGEST_SENTENCE])).strip()
            if words:
                goes_on = before.endswith((":", "?")) or not re.search(r"\w", words)
                yield f"{before} {words}" if goes_on else words
                before = words


def _plain(text: str) -> str:
    return normalize(_DASHES.sub("-", text.translate(_SIGNS)))


def _refuses(words: str) -> bool:
    return bool(_REFUSES.search(_ENCOURAGES.sub(" ", words)))


def _rules_out_email(words: str) -> bool:
    if _NO_EMAILS.search(_ENCOURAGES.sub(" ", words)):
        return True
    is_about_it = _BY_EMAIL.search(words) and re.search(rf"{_PAPER}|{_APPLY}", words)
    return bool(is_about_it) and _refuses(words)


def _asks_by_email(words: str) -> bool:
    if _refuses(words):
        return False
    for request in _REQUESTS:
        for match in request.finditer(words):
            address = words.find("@", match.start())
            if address < 0:  # 'Applications by email only'
                address = match.end() - 1
            # From the address before this one to the end of the clause
            start = words.rfind("@", 0, address) + 1
            end = _CLAUSE_END.search(words, max(match.end(), address + 1))
            about = words[start : end.start() if end else None]
            if not (_SOMETHING_ELSE.search(about) or _NO_REQUEST.search(words[start:address])):
                return True
    return False
