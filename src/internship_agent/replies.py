"""Finds answers to sent applications in the student's own inbox, and guesses what they mean.

Everything here is rules that run on this computer. The text of an email goes to no other service,
is not stored and is not logged. The guess only words a question: the student decides.
"""

import email
import email.policy
import hashlib
import imaplib
import logging
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.errors import MessageError
from email.header import decode_header, make_header
from email.message import EmailMessage, Message
from email.utils import parseaddr, parsedate_to_datetime
from typing import Protocol

from .inbox import InboxError
from .models import ReplyKind, Stage
from .store import SentApplication
from .text import html_to_text, normalize

log = logging.getLogger(__name__)

# Their mails name companies all the time, and are read as job alerts.
_JOB_SITES = frozenset({"linkedin.com", "pracuj.pl", "olx.pl", "indeed.com", "justjoin.it"})
# Many companies or people share these, so the domain does not say who wrote.
_SHARED_DOMAINS = _JOB_SITES | {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
    "icloud.com", "proton.me", "protonmail.com", "wp.pl", "o2.pl", "onet.pl", "op.pl",
    "interia.pl", "gazeta.pl", "greenhouse.io", "greenhouse-mail.io", "lever.co", "ashbyhq.com",
    "smartrecruiters.com", "workable.com", "workablemail.com", "myworkday.com", "recruitee.com",
    "teamtailor.com", "teamtailor-mail.com", "traffit.com", "erecruiter.pl", "personio.de",
    "bamboohr.com", "breezy.hr", "icims.com", "successfactors.com",
}  # fmt: skip
_COUNTRY_SUFFIX = {"com", "co", "org", "net", "edu", "gov"}  # as in example.com.pl
_COMPANY_FORM = re.compile(
    r"(?: (?:sp z o ?o|spolka|sa|s a|sk|sp k|gmbh|ag|ltd|limited|inc|llc|plc|corp|polska|poland))+$"
)
# An application made on a website is recorded later than it happened.
_TOLERANCE = timedelta(days=1)

# The line above a quoted email.
_QUOTED = re.compile(
    r"^[ \t]*(?:on\b.{0,200}?\bwrote:|w dniu\b.{0,200}?\bnapisa[^\n]*"
    r"|-{2,}\s*(?:original|oryginalna|forwarded)[^\n]*"
    r"|(?:from|od):[^\n]*(?:@|\n{1,2}[ \t]*(?:sent|date|to|wys[^\s:]*|data|do):)[^\n]*)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_MAIL_SERVERS = frozenset({"mailer-daemon", "postmaster"})
_LONGEST_TEXT = 20_000  # characters. What an answer means stands at its beginning.
_NOT_A_PERSON = re.compile(
    r"no-?reply|do-?not-?reply|newsletter|news|notif|powiadom|info|shop|sklep|order|zamow|billing|"
    r"faktur|support|help|marketing|promo"
)
_SENTENCE_END = re.compile(r"[.!?:;]\s+|\n\s*\n")
# "If your profile matches, we will invite you": says what may happen, not what did.
_MAYBE = re.compile(
    r"\b(?:if|should you|in case|unless|once|whether|jesli|jezeli|gdy|gdyby|w przypadku|o ile)\b"
)
_TO_EVERYONE = re.compile(
    r"\b(?:if (?:your|you are|we|there)|(?:selected|shortlisted|chosen|successful) (?:candidate|"
    r"applicant|person)\w*|wybran\w+ (?:kandydat|osob|aplika)\w*|(?:jesli|jezeli) (?:twoj|pan|"
    r"panstwa|uznamy)\w*)"
)
# One rule per line, in lower case and without accents. "~" stands for up to four words, and "@"
# for a conversation: people also offer an interview.
# The order matters: a rejection often thanks for the interview, and an offer does too.
_RULES: dict[ReplyKind, str] = {
    "rejection": r"""
        not (to |be |been |able to |going to )*(mov|proceed|progress|go|advanc)\w* ~(forward|further|ahead)\b
        not (to |be |been |able to |going to )*(mov|proceed|progress|tak|continu)\w* ~with (you|your)\b
        not (to |be |been |able to |going to )*(tak|continu)\w* ~further\b
        not (been |be )?(selected|successful|shortlisted)\b
        (unable to|not (to |be |able to )*)\s?(offer|invit|progress|proceed)\w* (you|your|further|with)\b
        (mov|proceed|go|pursu|cho|deci|select|continu)\w*\b.{0,60}\b(other|another|different) (candidate|applicant)
        (position|role|vacancy|internship|opening) ~(filled|closed|cancelled|no longer (open|available))\b
        regret to (inform|tell|let|say)\b(?!.*\b(reschedul|postpon|delay))
        unsuccessful\b
        (application|candidacy) ~(rejected|declined)\b
        nie (zostal\w* |bedziemy |mozemy |jestesmy w stanie |udalo )~(zakwalifikowan|wybran|zapros|kontynu)
        nie (mozemy|jestesmy w stanie|bedziemy mogli) ~(zapropon|zaofer)
        nie zdecydowalismy sie\b
        (zdecydowalismy|postanowilismy|wybralismy) ~(nie|inn\w+|kandydat\w*)\b
        inn(ego|ych|ymi|emu) (kandydat|osob)
        z przykroscia\b(?!.*\b(przeloz|przesun|opozn))
        (aplikacja|kandydatura) ~odrzucon
        rekrutacj\w+ ~(zakonczon|zamkniet|anulowan)
    """,  # noqa: E501
    "job_offer": r"""
        (pleased|happy|delighted|excited|thrilled|glad|like) to (formally )?(offer you|extend)\b(?! @)
        offer you (the|a|an|our) (?!([\w'-]+ )?(interview|call|meeting|chat)\b)~(position|role|job|internship|place)\b
        (offer letter|letter of offer|offer of employment)\b
        (zaproponowac|zaoferowac|proponujemy|oferujemy) ~(staz|prace|pracy|praktyk|stanowisk|wspolprac|umow)
        (przedstawi|zloz|przesyla|przesla)\w* ~ofert\w+ (prac|staz|wspolprac|zatrudni)
    """,  # noqa: E501
    "interview": r"""
        (offer you|extend) @
        interview ~(rescheduled|postponed|moved)\b
        rozmow\w+ ~(przeloz|przesun)
        invit(e|ing|ation) ~(to|for) ~(interview|call|meeting|chat|conversation|talk|visit)\b
        invit(e|ing|ation) ~(to|for) ~(assessment|test|challenge|task|stage|round)\b
        (schedule|arrange|book|set up|plan|organi[sz]e) ~(interview|call|meeting|chat|conversation|slot)\b
        (your|share|about) ~availability\b
        when (are|would|will) you (be )?(available|free)\b
        (coding|technical|online|recruitment|take-home) (\w+ )?(test|task|challenge|assessment|exercise)\b
        (mov|proceed|progress|advanc)\w* ~(to|with) ~(next|second|final) (step|stage|round)\b
        interview invitation\b
        (phone|video|online|technical|first) interview\b
        zapr(osic|oszenie|aszamy|aszam|osimy) ~(na|do) ~(rozmow|spotkani|etap|call|test|zadani)
        rozmow\w+ (kwalifikacyjn|rekrutacyjn|telefoniczn|online|wstepn)
        umowic ~(rozmow|spotkani|termin)
        (dogodn\w+ termin|dostepnosc|kiedy ~dostepn)
        zadani\w+ (rekrutacyjn|testow|techniczn|domow)
    """,  # noqa: E501
    "received": r"""
        thank(s| you) ~for ~(appl\w+|interest|submi\w+|cv|resume)\b
        (received|got) ~(application|cv|resume)\b
        application ~(received|submitted)\b
        dziekujemy ~za ~(aplik|zgloszeni|zainteresowani|cv|przesla)
        (otrzymalismy|potwierdzamy) ~(aplikacj|zgloszeni|cv)
    """,
}


def _compiled(rules: str) -> re.Pattern[str]:
    meeting = r"(?:[\w'-]+ ){0,3}(?:interview|call|meeting|chat|invitation|assessment|test)\b"
    lines = [
        line.strip().replace("~", r"(?:[\w'-]+ ){0,4}").replace("@", meeting)
        for line in rules.strip().splitlines()
    ]
    return re.compile("|".join(rf"\b(?:{line})" for line in lines))


_SIGNS = {kind: _compiled(rules) for kind, rules in _RULES.items()}


@dataclass(frozen=True)
class Reply:
    key: str  # recognizes the email again, without keeping anything it says
    kind: ReplyKind
    received_at: datetime
    job_ids: tuple[int, ...]  # several when the email does not say which application it means


@dataclass(frozen=True)
class Header:
    key: str
    sender: str
    sender_name: str
    subject: str
    sent_at: datetime
    references: frozenset[str]


class Mails(Protocol):
    def find(self, since: date) -> list[str]: ...

    def headers(self, numbers: Sequence[str]) -> Iterator[tuple[str, bytes]]: ...

    def message(self, number: str) -> bytes | None: ...


def is_news(kind: ReplyKind, stage: Stage | None) -> bool:
    """Whether an answer can change what the student has recorded.

    Dates and questions go back and forth before an interview. They are announced, but none of
    them is a new stage, so none of them asks for one.
    """
    return stage is None or kind in {"job_offer", "rejection", "undelivered"}


def find_replies(
    inbox: Mails,
    applications: Sequence[SentApplication],
    since: date,
    own_address: str,
    is_known: Callable[[str], bool],
    now: datetime,
) -> list[Reply]:
    """Oldest first. The text of an email is read only when its headers fit an application."""
    own = own_address.strip().lower()
    replies: dict[str, Reply] = {}  # Two copies of one email are one answer.
    for number, raw in inbox.headers(inbox.find(since)):
        try:
            header = read_header(raw, now)
            if header.sender == own or header.key in replies or is_known(header.key):
                continue
            matches, is_certain = match(header, applications)
            if matches and (reply := _read(inbox, number, header, matches, is_certain)):
                replies[reply.key] = reply
        except (InboxError, OSError, imaplib.IMAP4.error):
            raise  # The connection, not this email.
        except Exception as error:
            # Strangers write these. One that Python cannot read must not stop every later search.
            log.warning("An email was left out, it cannot be read: %s", type(error).__name__)
    return sorted(replies.values(), key=lambda reply: reply.received_at)


def _read(
    inbox: Mails,
    number: str,
    header: Header,
    matches: list[SentApplication],
    is_certain: bool,
) -> Reply | None:
    kind: ReplyKind = "undelivered"
    if header.sender.partition("@")[0] not in _MAIL_SERVERS:
        content = inbox.message(number)
        if content is None:  # deleted in the meantime
            return None
        text = text_of(content)
        kind = classify(header.subject, text)
        # Companies also send receipts and newsletters. A name alone is not enough.
        if kind == "unclear" and not is_certain:
            return None
        matches = _with_title(matches, f"{header.subject}\n{text}")
    ids = tuple(application.job_id for application in matches)
    return Reply(header.key, kind, header.sent_at, ids)


def read_header(raw: bytes, now: datetime) -> Header:
    """Strangers write these, so nothing in them may stop the program."""
    message = email.message_from_bytes(raw)
    # Taken apart before it is decoded, because a name may contain a comma. Some programs forget
    # the quotes around such a name, and then parseaddr finds no address.
    sender = str(message.get("From", ""))
    parts = re.match(r"(.*)<([^<>\s]+@[^<>\s]+)>", sender, re.DOTALL)
    name, address = parts.groups() if parts else parseaddr(sender)
    sent_at = now
    with suppress(ValueError, TypeError, OverflowError):
        date_line = parsedate_to_datetime(_decoded(message, "Date"))
        sent_at = min(now, date_line if date_line.tzinfo else date_line.replace(tzinfo=UTC))
    own_id = _decoded(message, "Message-ID").strip()
    ids = re.findall(r"<[^<>\s]+>", _decoded(message, "In-Reply-To", "References"))
    return Header(
        key=hashlib.sha256(own_id.encode() if own_id else raw).hexdigest(),
        sender=address.strip().lower(),
        sender_name=_decode(name),
        subject=_decoded(message, "Subject"),
        sent_at=sent_at,
        references=frozenset(ids),
    )


def _decoded(message: Message, *names: str) -> str:
    return " ".join(_decode(str(message.get(name, ""))) for name in names)


def _decode(value: str) -> str:
    try:
        return str(make_header(decode_header(value)))
    except (ValueError, LookupError, MessageError):  # a broken encoding, or an unknown one
        return value


def match(
    header: Header, applications: Sequence[SentApplication]
) -> tuple[list[SentApplication], bool]:
    """Applications this email can be about, and whether the sender leaves no doubt."""
    answered = [one for one in applications if one.mail_id and one.mail_id in header.references]
    if answered:
        return answered, True
    earlier = [one for one in applications if one.applied_at - _TOLERANCE <= header.sent_at]
    domain = _domain(header.sender)
    if domain in _JOB_SITES:
        return [], False
    if written_to := [one for one in earlier if (one.recipient or "").lower() == header.sender]:
        return written_to, True
    same = [one for one in earlier if domain and _domain(one.recipient or "") == domain]
    if same and domain not in _SHARED_DOMAINS:
        # A shop can be an employer too, and its receipts are not answers.
        return same, not _NOT_A_PERSON.search(header.sender.partition("@")[0])
    return [one for one in earlier if _is_named(one.company, header, domain)], False


def _domain(address: str) -> str:
    """'jobs@mail.example.com.pl' belongs to 'example.com.pl'."""
    labels = address.rpartition("@")[2].lower().split(".")
    is_long = len(labels) > 2 and labels[-2] in _COUNTRY_SUFFIX
    return ".".join(labels[-3 if is_long else -2 :]) if len(labels) > 1 else ""


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", normalize(text)))


def _is_named(company: str, header: Header, domain: str) -> bool:
    name = _COMPANY_FORM.sub("", _words(company))
    if len(name) < 3:
        return False
    label = domain.split(".")[0].replace("-", "")
    is_theirs = domain not in _SHARED_DOMAINS and label == name.replace(" ", "")
    said = (f" {_words(text)} " for text in (header.sender_name, header.subject))
    return is_theirs or any(f" {name} " in text for text in said)


def _with_title(applications: list[SentApplication], text: str) -> list[SentApplication]:
    """With several applications at one company, the title tells which one is meant."""
    if len(applications) == 1:
        return applications
    words = f" {_words(text)} "
    named = [one for one in applications if f" {_words(one.title)} " in words]
    return named or applications


def text_of(raw: bytes) -> str:
    """What the sender wrote, without the quoted application below it."""
    message = email.message_from_bytes(raw, policy=email.policy.default)
    assert isinstance(message, EmailMessage)
    texts = []
    for kind in ("plain", "html"):
        with suppress(LookupError, ValueError, AttributeError, MessageError):
            body = message.get_body((kind,))
            content = str(body.get_content()) if body else ""
            if kind == "html":  # One line is one paragraph there.
                content = html_to_text(content).replace("\n", "\n\n")
            texts.append(_without_quote(content[:_LONGEST_TEXT]))
    return "\n\n".join(texts)


def _without_quote(content: str) -> str:
    lines = content.splitlines()
    own = [line for line in lines if not line.lstrip().startswith(">")]
    if len(own) < len(lines):  # Every quoted line is marked, so the answer may stand below them.
        return _QUOTED.sub("", "\n".join(own))
    quoted = _QUOTED.search(content)
    return content[: quoted.start()] if quoted else content


def classify(subject: str, text: str) -> ReplyKind:
    """'unclear' when no rule fits. The rules know English and Polish."""
    # The subject of an answer is the student's own.
    own_subject = "" if re.match(r"\s*(?:re|odp|aw|sv)\s*:", subject, re.IGNORECASE) else subject
    sentences = [_plain(one) for one in _SENTENCE_END.split(f"{own_subject}\n\n{text}")]
    for kind, sign in _SIGNS.items():
        for sentence in sentences:
            found = sign.search(sentence)
            if found and (kind == "received" or not _is_conditional(sentence, found.start())):
                return kind
    return "unclear"


def _plain(sentence: str) -> str:
    text = normalize(sentence.replace("\u2019", "'"))
    text = (
        text.replace("won't", "will not").replace("can't", "can not").replace("cannot", "can not")
    )
    return text.replace("n't", " not")


def _is_conditional(sentence: str, start: int) -> bool:
    return bool(_MAYBE.search(sentence, 0, start) or _TO_EVERYONE.search(sentence))
