"""Decides whether two listings are the same opening.

From strongest to weakest evidence:
1. The id the hiring system gave the opening, from its API or read out of the link.
2. The link and the title, for listings without an id.
3. Company and title, only between different sources and only when nothing contradicts it.

Showing an opening twice costs a glance. Hiding one costs an internship. So when the evidence is
unclear, both are kept.
"""

import hashlib
import json
import re
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit

from .filters import in_warsaw
from .models import Job
from .text import normalize

# The company's own hiring system, which gives every opening its own id.
FIRST_PARTY = frozenset(
    {
        "greenhouse", "ashby", "lever", "smartrecruiters", "workable",
        "amazon", "microsoft", "successfactors",
    }
)  # fmt: skip

_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_IDS_IN_LINKS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (provider, re.compile(pattern, re.IGNORECASE))
    for provider, pattern in (
        ("greenhouse", r"[?&]gh_jid=(\d+)"),
        ("greenhouse", r"greenhouse\.io/[^?#]*jobs/(\d+)"),
        ("ashby", rf"jobs\.ashbyhq\.com/[^/?#]+/({_UUID})"),
        ("lever", rf"jobs\.(?:eu\.)?lever\.co/[^/?#]+/({_UUID})"),
        ("smartrecruiters", r"jobs\.smartrecruiters\.com/[^/?#]+/(\d+)"),
        ("workable", r"apply\.workable\.com/(?:[^/?#]+/)?j/([0-9a-f]{8,12})\b"),
        ("amazon", r"amazon\.jobs/(?:[a-z-]+/)?jobs/(\d+)"),
        ("microsoft", r"apply\.careers\.microsoft\.com/careers/job/(\d+)"),
        ("adzuna", r"adzuna\.[a-z.]+/[^?#]*?(?:ad|details)/(\d+)"),
        ("linkedin", r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d+)"),
        ("indeed", r"indeed\.com/[^#]*[?&]jk=([0-9a-f]+)"),
        ("pracuj", r"pracuj\.pl/[^?#]*,oferta,(\d+)"),
        ("olx", r"olx\.pl/[^?#]*-ID(\w+)\.html"),
    )
)
_TRACKING = re.compile(
    r"^(utm|utm_.*|mc_.*|gh_src|gclid|fbclid|ref|refid|trk|trk.*|trackingid|lipi|midtoken|otptoken|"
    r"source|src|lever-source.*|lever-origin)$",
    re.IGNORECASE,
)

_SEASONS = (
    ("spring", r"spring|wiosn\w*"),
    ("summer", r"summer|lato|latem|letni\w*|wakac\w*"),
    ("autumn", r"autumn|fall|jesie\w*"),
    ("winter", r"winter|zim\w*"),
)
_PERIODS = tuple(
    (season, re.compile(rf"\b(?:{words})\s+(?:\w+\s+){{0,2}}(20\d\d)\b"))
    for season, words in _SEASONS
)
_COMPANY_FORM = re.compile(
    r"(?: (?:sp z o ?o|spolka|sa|s a|sk|sp k|gmbh|ag|ltd|limited|inc|llc|plc|corp|polska|poland))+$"
)
# A company may post the same title every year. Sites show one posting within days of each other.
_SAME_POSTING_DAYS = 60


def canonical_link(url: str) -> str:
    """The link without the parts that differ between emails and visits to the same page."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:
        return url.strip()
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k))
    return f"{host}{parts.path.rstrip('/')}" + (f"?{urlencode(query)}" if query else "")


def _id_in_link(url: str) -> str:
    for provider, pattern in _IDS_IN_LINKS:
        if match := pattern.search(url):
            return f"{provider}:{match.group(1)}"
    return ""


def listing_keys(job: Job) -> list[str]:
    """Keys that identify this listing, best first.

    The title is part of the link key, because a link without an id can be a page that lists all
    of a company's jobs.
    """
    link_key = f"link:{canonical_link(job.url)}|{normalize(job.title)}"
    provider_id = job.provider_id or _id_in_link(job.url)
    return [provider_id, link_key] if provider_id else [link_key]


def title_key(job: Job) -> str:
    """Where to look for the same opening on another site. Empty when the company is unknown."""
    return f"{normalize(job.company)}|{normalize(job.title)}" if job.company else ""


def company_key(company: str) -> str:
    """The same for 'Allegro Sp. z o.o.' and 'allegro'. Only Latin letters and digits count."""
    return _COMPANY_FORM.sub("", " ".join(re.findall(r"[a-z0-9]+", normalize(company))))


def revision(job: Job) -> str:
    """The same as long as the page says the same. Changes in case and spaces do not count."""
    content = (normalize(f"{job.title} {job.description}"), normalize(job.location), job.is_remote)
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def has_changed(stored: Job, seen: Job) -> bool:
    """True when the company edited its own page in a way that can change the answer.

    Only the company's own page gives the whole text. Alerts and search engines cut it differently
    from day to day, which would look like an edit and cost an AI request every time.
    """
    if seen.source != stored.source or seen.source not in FIRST_PARTY or not seen.description:
        return False
    return revision(stored) != revision(seen)


def _periods(job: Job) -> set[tuple[str, str]]:
    text = normalize(f"{job.title} {job.description}")
    return {(season, year) for season, pattern in _PERIODS for year in pattern.findall(text)}


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def contradict(a: Job, b: Job) -> bool:
    """True when two listings with one company and title are clearly different openings.

    Missing information never counts as a contradiction. A shortened copy of an advert mentions
    a subset of the periods in the full one, so real copies are never split by them.
    """
    if a.team and b.team and normalize(a.team) != normalize(b.team):
        return True
    if a.location and b.location and in_warsaw(a.location) != in_warsaw(b.location):
        return True
    if a.posted_at and b.posted_at:
        gap = abs(_utc(a.posted_at) - _utc(b.posted_at))
        if gap.days > _SAME_POSTING_DAYS:
            return True
    periods_a, periods_b = _periods(a), _periods(b)
    return bool(periods_a and periods_b and periods_a.isdisjoint(periods_b))
