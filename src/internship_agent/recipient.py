"""The address that an application may go to: only one that the company itself gives for that.

Nothing is guessed. With any doubt there is no address, and the student gets the listing's own page.
Being wrong here would hand a CV to a stranger, so all of these have to hold:

1. The text comes from the company's own page, not from a search engine or an alert email.
2. A sentence asks for applications at this address, word for word (`application_request.py`).
3. Nothing else in the listing speaks against it: no refusal of emails, no other use of the address,
   and no request to apply on a page, unless the listing says that either will do.
4. The address belongs to the company: its name is in the domain.
5. It is the only address for which that is true.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .application_request import (
    Verdict,
    asks_elsewhere,
    judge,
    offers_a_choice,
    plain,
    refuses,
    rules_out_email,
)
from .identity import FIRST_PARTY, company_key
from .models import Job

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# A letter of another alphabet can look like a Latin one, so nothing may touch the address.
_TOUCHES_START = re.compile(r"[\w@.%+-]$")
_TOUCHES_END = re.compile(r"[\w@%+-]|\.\w")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
_JOINS = re.compile(r"[^\w@]*(?:(?:or|and|and/or|lub|albo|i|oraz)\b)?[^\w@]*")

# Polish listings nearly always include a data protection officer's address (IOD / RODO).
# Applications must never go there.
_NOT_FOR_APPLICATIONS = re.compile(
    r"^(iod|iodo|rodo|gdpr|dpo|privacy|dane|odo|daneosobowe|no-?reply|donotreply|"
    r"accommodations?|accessibility|support|help|helpdesk|pomoc|press|media|abuse|legal|security|"
    r"compliance|sales|billing|invoices?|faktury|complaints?|reklamacje|referrals?|polecenia|"
    r"agenc(?:y|ies)|partners?|webmaster|postmaster)\b|"
    r"(iod|rodo|gdpr|privacy|ochronadanych|noreply|accommodation)",
    re.IGNORECASE,
)
# As in 'acme.com.pl', where the name stands one place further to the left.
_SHARED_ENDINGS = frozenset({"com", "co", "org", "net", "edu", "gov", "ac"})
_SHORTEST_BEGINNING = 4
_SHOWN = 200  # characters on each side of the address


@dataclass(frozen=True)
class Recipient:
    address: str
    sentence: str  # in the listing's own words, so that the student can see why


def application_address(job: Job) -> str | None:
    found = find_recipient(job)
    return found.address if found else None


def find_recipient(job: Job) -> Recipient | None:
    if job.source not in FIRST_PARTY or not company_key(job.company):
        return None
    asked: dict[str, tuple[Verdict, str]] = {}
    doubted: set[str] = set()
    possible: set[str] = set()
    is_elsewhere = False
    for sentence, context in _sentences(job.description):
        words = plain(_EMAIL.sub(" @ ", sentence))
        if rules_out_email(words):
            return None
        is_elsewhere = is_elsewhere or asks_elsewhere(words)
        verdicts = list(_verdicts(context, words, job))
        here = {address for address, verdict in verdicts if verdict in {"asked", "asked_too"}}
        others = [one for one in verdicts if not _is_for_somebody_else(one[0])]
        unclear = {address for address, verdict in others if verdict == "unclear"} - here
        possible |= {address for address, verdict in others if verdict == "maybe"}
        for address, verdict in verdicts:
            if verdict == "something_else" or (address in here and unclear):
                doubted.add(address)
            elif address in here and (address not in asked or verdict == "asked_too"):
                asked[address] = (verdict, context)
    found = asked.keys() - doubted
    if len(found) != 1 or possible - found:
        return None
    (address,) = found
    verdict, source = asked[address]
    # Two different instructions, and none of them says that the other one will do as well.
    if is_elsewhere and verdict != "asked_too":
        return None
    if not _may_go_to(address, job.company):
        return None
    return Recipient(address, _excerpt(source, address))


def _excerpt(sentence: str, address: str) -> str:
    """The part around the address, if there is no end to it. Hidden characters are left out."""
    sentence = "".join(char for char in sentence if char.isprintable())
    place = re.search(re.escape(address), sentence, re.IGNORECASE)
    first, last = place.span() if place else (0, len(sentence))
    start, end = max(0, first - _SHOWN), last + _SHOWN
    before, after = "…" if start else "", "…" if end < len(sentence) else ""
    return f"{before}{sentence[start:end].strip()}{after}"


def _sentences(text: str) -> Iterator[tuple[str, str]]:
    """Every sentence, alone and with the question or heading that it answers.

    'Need an adjustment? Write to …' and 'Send your CV to:' above the address say something only
    together.
    """
    before = ""
    for line in text.splitlines():
        for part in _SENTENCE_END.split(line):
            sentence = part.strip()
            if not sentence:
                continue
            is_bare = not re.search(r"[^\W\d_]", _EMAIL.sub("", sentence))
            goes_on = before.endswith(("?", ":")) or is_bare
            yield sentence, f"{before} {sentence}".strip() if goes_on else sentence
            before = sentence


def _verdicts(context: str, sentence: str, job: Job) -> Iterator[tuple[str, Verdict]]:
    """What each address in the sentence is for."""
    is_refused, is_choice = refuses(sentence), offers_a_choice(sentence)
    matches = list(_EMAIL.finditer(context))
    ends = [0, *(match.end() for match in matches)]
    verdict: Verdict = "unclear"
    for number, match in enumerate(matches):
        address = match.group().rstrip(".").lower()
        before = context[ends[number] : match.start()]
        has_next = number + 1 < len(matches)
        after = context[match.end() : matches[number + 1].start() if has_next else None]
        if is_refused or _is_part_of_more(context, match):
            verdict = "something_else"
        elif not (number and _JOINS.fullmatch(plain(before))):  # else the same as the one before
            verdict = judge(_neutral(before, job), _neutral(after, job), has_next)
            if verdict == "asked" and is_choice:
                verdict = "asked_too"
        yield address, verdict


def _neutral(text: str, job: Job) -> str:
    """Without the names in this listing: a 'Customer Support Intern' is no address for support."""
    words = plain(text)
    for name, instead in ((plain(job.title), "position"), (company_key(job.company), "us")):
        if name:
            words = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", instead, words)
    return words


def _is_part_of_more(sentence: str, match: re.Match[str]) -> bool:
    before = sentence[max(0, match.start() - 1) : match.start()]
    return bool(_TOUCHES_START.search(before) or _TOUCHES_END.match(sentence, match.end()))


def _is_for_somebody_else(address: str) -> bool:
    return bool(_NOT_FOR_APPLICATIONS.search(address.partition("@")[0]))


def _may_go_to(address: str, company: str) -> bool:
    return not _is_for_somebody_else(address) and _is_of(address.partition("@")[2], company)


def _is_of(domain: str, company: str) -> bool:
    """'jobs.acme.com.pl' is of 'Acme Robotics Sp. z o.o.', and 'acme.example.com' is not."""
    *labels, ending = domain.split(".")
    if len(labels) > 1 and len(ending) == 2 and labels[-1] in _SHARED_ENDINGS:
        labels.pop()
    name = labels[-1].replace("-", "")
    words = company_key(company).split()
    beginnings = ["".join(words[:count]) for count in range(1, len(words) + 1)]
    return name == beginnings[-1] or (len(name) >= _SHORTEST_BEGINNING and name in beginnings)
