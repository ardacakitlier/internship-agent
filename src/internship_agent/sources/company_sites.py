"""Companies that publish their jobs on a site of their own.

Amazon and Microsoft answer searches with data. Sites made with SAP SuccessFactors publish a list of
all their pages for search engines, and mark the facts on every page. Their robots.txt is read
first, every time: when a site closes a part, this program stays out from then on.
"""

import html
import re
from collections.abc import Callable
from datetime import UTC, datetime
from html.parser import HTMLParser
from time import sleep
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

from ..filters import in_warsaw, is_internship_title, mentions_remote
from ..models import Job
from ..profile import Board
from ..text import html_to_text
from . import JobFilter, PartialResult, SourceError
from .robots import allows

AMAZON = "https://www.amazon.jobs"
MICROSOFT = "https://apply.careers.microsoft.com"
_PAGE = 100
_MOST_PAGES = 20  # of results, should a site never say that it is finished
_MOST_OPENED = 40  # pages of one site in one search
_PAUSE = 0.5  # seconds between two pages of one site
_LONG_PAUSE = 3.0  # Microsoft answers quick repetitions with an error


def ask_robots(client: httpx.Client, address: str) -> None:
    """Raises when the site does not want programs to open this address."""
    parts = urlsplit(address)
    answer = client.get(f"https://{parts.hostname}/robots.txt")
    if answer.status_code == 429 or answer.status_code >= 500:
        answer.raise_for_status()
    if answer.status_code < 400 and not allows(answer.text, parts.path):
        raise SourceError(f"{parts.hostname} does not allow programs", "forbidden")


def _day(text: str | None, form: str) -> datetime | None:
    try:
        return datetime.strptime(text or "", form).replace(tzinfo=UTC)
    except ValueError:
        return None  # The date is only shown. A listing without one is still a listing.


def _sections(*parts: tuple[str, str | None]) -> str:
    return "\n".join(f"{title}\n{html_to_text(text)}".strip() for title, text in parts if text)


def parse_amazon(data: Any, company: str) -> list[Job]:
    return [
        Job(
            source="amazon",
            title=item["title"].strip(),
            company=company,
            provider_id=f"amazon:{item['id_icims']}",
            team=item.get("job_category") or "",
            location=(item.get("normalized_location") or "").replace(", POL", ", Poland"),
            url=AMAZON + item["job_path"],
            description=_sections(
                ("", item.get("description")),
                ("Basic qualifications", item.get("basic_qualifications")),
                ("Preferred qualifications", item.get("preferred_qualifications")),
            ),
            is_remote=mentions_remote(item.get("normalized_location") or ""),
            posted_at=_day(item.get("posted_date"), "%B %d, %Y"),
        )
        for item in data["jobs"]
    ]


def read_amazon(client: httpx.Client, board: Board, wanted: JobFilter) -> list[Job]:
    """All jobs in the country `board.token`, because a search for 'intern' misses trainees."""
    address = f"{AMAZON}/en/search.json"
    ask_robots(client, address)
    jobs: list[Job] = []
    for page in range(_MOST_PAGES):
        query: dict[str, str | int] = {
            "normalized_country_code[]": board.token,
            "result_limit": _PAGE,
            "offset": page * _PAGE,
        }
        data = _json(client, address, query)
        jobs += [job for job in parse_amazon(data, board.company) if wanted(job)]
        if (page + 1) * _PAGE >= data["hits"]:
            break
        sleep(_PAUSE)
    return jobs


def parse_microsoft(item: Any, company: str) -> Job:
    """One result, or the page of one job, which says more."""
    posted = item.get("postedTs")
    places = {"onsite": "office", "hybrid": "hybrid", "remote": "remote"}
    option = places.get(str(item.get("workLocationOption")).lower())
    return Job(
        source="microsoft",
        title=item["name"],
        company=company,
        provider_id=f"microsoft:{item['id']}",
        team=item.get("department") or "",
        location=" / ".join(item.get("locations") or []),
        url=MICROSOFT + item["positionUrl"],
        description=_sections(
            ("", item.get("jobDescription")),
            ("Work site", ", ".join(item.get("efcustomTextWorkSite") or [])),
        ),
        is_remote=option == "remote",
        workplace=option,  # type: ignore[arg-type]
        posted_at=datetime.fromtimestamp(posted, UTC) if posted else None,
    )


def read_microsoft(client: httpx.Client, board: Board, wanted: JobFilter) -> list[Job]:
    """The results have no descriptions, so those are fetched for wanted jobs only."""
    address = f"{MICROSOFT}/api/pcsx/search"
    ask_robots(client, address)
    site: dict[str, str | int] = {"domain": "microsoft.com"}
    found: list[Any] = []
    for _ in range(_MOST_PAGES):
        query = {**site, "query": "", "location": board.token, "start": len(found)}
        data = _json(client, address, query)["data"]
        found += data["positions"]
        if not data["positions"] or len(found) >= data["count"]:
            break
        sleep(_LONG_PAUSE)
    jobs = []
    for item in found:
        if wanted(parse_microsoft(item, board.company)):
            sleep(_LONG_PAUSE)
            query = {**site, "position_id": item["id"]}
            details = _json(client, f"{MICROSOFT}/api/pcsx/position_details", query)["data"]
            jobs.append(parse_microsoft({**item, **details}, board.company))
    return jobs


def _json(client: httpx.Client, address: str, query: dict[str, str | int]) -> Any:
    response = client.get(address, params=query)
    response.raise_for_status()
    return response.json()


_LINK = re.compile(r"<loc>\s*(.*?)\s*</loc>")
# '/job/Warszawa-Data-Intern-00-124/1464964433/': the place, the title, the postal code, the id.
_JOB_PAGE = re.compile(r"/job/(?P<words>[^/]+)/(?P<id>\d+)/?$")
_POLISH_POSTCODE = re.compile(r"-\d\d-\d{3}$")


def _is_promising(words: str) -> bool:
    text = words.replace("-", " ")
    is_near = bool(_POLISH_POSTCODE.search(words)) or in_warsaw(text) or mentions_remote(text)
    return is_near and is_internship_title(text)


class _Facts(HTMLParser):
    """The facts that the page marks for search engines, by their name in schema.org."""

    _LONG = frozenset({"title", "description"})
    _PLACE = frozenset({"addressLocality", "addressCountry", "streetAddress"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.found: dict[str, str] = {}
        self.places: list[dict[str, str]] = []
        self._name = self._tag = ""
        self._depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        name = values.get("itemprop") or ""
        if self._name:
            self._depth += tag == self._tag
            self._add(self.get_starttag_text() or "")
        elif name in self._LONG and name not in self.found and "content" not in values:
            self._name, self._tag, self._depth = name, tag, 1
            self.found[name] = ""
        elif name == "address":
            self.places.append({})
        elif name in self._PLACE and self.places:
            self.places[-1][name] = values.get("content") or ""
        elif name and values.get("content"):
            self.found.setdefault(name, values["content"] or "")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._name:
            self._add(self.get_starttag_text() or "")
        else:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        # Only tags of the same kind are counted, because pages forget to close paragraphs.
        self._depth -= tag == self._tag
        if self._name and not self._depth:
            self._name = self._tag = ""
        self._add(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        self._add(data)

    def handle_entityref(self, name: str) -> None:
        self._add(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self._add(f"&#{name};")

    def _add(self, markup: str) -> None:
        if self._name:
            self.found[self._name] += markup


def _city(place: dict[str, str]) -> str:
    """Some places name the city, and others write it in one line: 'Warszawa, PL, 00-124'."""
    if city := place.get("addressLocality"):
        return ", ".join(part for part in (city, place.get("addressCountry")) if part)
    return re.sub(r", \d\d-\d{3}$", "", place.get("streetAddress", ""))


def parse_successfactors(page: str, url: str, company: str) -> Job:
    reader = _Facts()
    reader.feed(page)
    facts = reader.found
    location = " / ".join(dict.fromkeys(filter(None, map(_city, reader.places))))
    path = urlsplit(url)
    number = _JOB_PAGE.search(path.path)
    return Job(
        source="successfactors",
        title=" ".join(html_to_text(facts["title"]).split()),
        company=company,
        provider_id=f"successfactors:{path.hostname}:{number['id']}" if number else "",
        location=location,
        url=url,
        description=html_to_text(facts["description"]),
        is_remote=mentions_remote(location),
        posted_at=_day(facts.get("datePosted"), "%a %b %d %H:%M:%S UTC %Y"),
        closes_at=_day(facts.get("validThrough"), "%a %b %d %H:%M:%S UTC %Y"),
    )


def read_successfactors(client: httpx.Client, board: Board, wanted: JobFilter) -> list[Job]:
    """`board.token` is the address of the site, such as 'careers.example.com'.

    The links hold the place and the title. Only pages that they make look right are opened.
    """
    sitemap = f"https://{board.token}/sitemap.xml"
    ask_robots(client, f"https://{board.token}/job/")
    listed = client.get(sitemap)
    listed.raise_for_status()
    links = [html.unescape(link) for link in _LINK.findall(listed.text)]
    if not links:
        raise ValueError("a sitemap without links")
    jobs: list[Job] = []
    opened = 0
    for link in links:
        parts = urlsplit(link)
        page = _JOB_PAGE.search(unquote(parts.path))
        if parts.hostname != board.token or not page or not _is_promising(page["words"]):
            continue
        if opened == _MOST_OPENED:
            raise PartialResult(jobs, [board.company])
        opened += 1
        sleep(_PAUSE)
        answer = client.get(link)
        if answer.status_code in {404, 410}:
            continue  # closed since the list was written
        answer.raise_for_status()
        job = parse_successfactors(answer.text, link, board.company)
        if wanted(job):
            jobs.append(job)
    return jobs


SiteReader = Callable[[httpx.Client, Board, JobFilter], list[Job]]
SITES: dict[str, SiteReader] = {
    "amazon": read_amazon,
    "microsoft": read_microsoft,
    "successfactors": read_successfactors,
}
