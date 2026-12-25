"""Company career pages: through the public APIs of their hiring systems, or on a site of their own.

No keys are needed. The companies stand in `companies.py`.
"""

import html
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Any

import httpx

from ..filters import mentions_remote
from ..models import Job, Reading, Workplace
from ..profile import Board
from ..text import html_to_text
from . import JobFilter, PartialResult, Report, SourceError, problem_of
from .company_sites import SITES

SMARTRECRUITERS = "https://api.smartrecruiters.com/v1/companies"
_PAGE = 100
_AT_ONCE = 6


def _id(provider: str, item: Any) -> str:
    return f"{provider}:{item['id']}" if item.get("id") else ""


def _date(value: str | None) -> datetime | None:
    """None when it cannot be read: dates are only shown, and no reason to lose a whole company."""
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def _workplace(value: object) -> Workplace | None:
    """Lever and Ashby have the same three words, in another case. A new one is not guessed."""
    words: dict[str, Workplace] = {"remote": "remote", "hybrid": "hybrid", "onsite": "office"}
    return words.get(str(value or "").lower().replace("-", ""))


def parse_greenhouse(data: Any, company: str) -> list[Job]:
    return [
        Job(
            source="greenhouse",
            title=item["title"],
            company=company,
            provider_id=_id("greenhouse", item),
            team=", ".join(d["name"] for d in item.get("departments") or [] if d.get("name")),
            location=(item.get("location") or {}).get("name") or "",
            url=item["absolute_url"],
            # Greenhouse escapes the HTML once more inside the JSON.
            description=html_to_text(html.unescape(item.get("content") or "")),
            is_remote=mentions_remote((item.get("location") or {}).get("name") or ""),
            posted_at=_date(item.get("first_published")),
            closes_at=_date(item.get("application_deadline")),
        )
        for item in data["jobs"]
    ]


def parse_ashby(data: Any, company: str) -> list[Job]:
    jobs = []
    for item in data["jobs"]:
        if not item.get("isListed", True):
            continue
        places = [item.get("location") or ""]
        places += [p.get("location") or "" for p in item.get("secondaryLocations") or []]
        jobs.append(
            Job(
                source="ashby",
                title=item["title"],
                company=company,
                provider_id=_id("ashby", item),
                team=item.get("team") or item.get("department") or "",
                location=" / ".join(p for p in places if p),
                url=item["jobUrl"],
                description=item.get("descriptionPlain") or "",
                is_remote=bool(item.get("isRemote")),
                workplace=_workplace(item.get("workplaceType")),
                posted_at=_date(item.get("publishedAt")),
            )
        )
    return jobs


def parse_lever(data: Any, company: str) -> list[Job]:
    jobs = []
    for item in data:
        categories = item.get("categories") or {}
        places = categories.get("allLocations") or [categories.get("location") or ""]
        sections = [item.get("descriptionPlain") or ""]
        sections += [
            f"{part.get('text', '')}\n{html_to_text(part.get('content', ''))}"
            for part in item.get("lists") or []
        ]
        sections.append(item.get("additionalPlain") or "")
        created = item.get("createdAt")
        jobs.append(
            Job(
                source="lever",
                title=item["text"],
                company=company,
                provider_id=_id("lever", item),
                team=categories.get("team") or categories.get("department") or "",
                location=" / ".join(places),
                url=item["hostedUrl"],
                description="\n".join(s for s in sections if s.strip()),
                is_remote=item.get("workplaceType") == "remote",
                workplace=_workplace(item.get("workplaceType")),
                posted_at=datetime.fromtimestamp(created / 1000).astimezone() if created else None,
            )
        )
    return jobs


def parse_smartrecruiters(data: Any, company: str) -> list[Job]:
    jobs = []
    for item in data["content"]:
        place = item.get("location") or {}
        jobs.append(
            Job(
                source="smartrecruiters",
                title=item["name"],
                company=company,
                provider_id=_id("smartrecruiters", item),
                team=(item.get("department") or {}).get("label") or "",
                location=", ".join(p for p in (place.get("city"), place.get("country")) if p),
                url=f"https://jobs.smartrecruiters.com/{item['company']['identifier']}/{item['id']}",
                is_remote=bool(place.get("remote")),
                workplace="hybrid" if place.get("hybrid") else None,
                posted_at=_date(item.get("releasedDate")),
            )
        )
    return jobs


def parse_smartrecruiters_details(data: Any) -> str:
    sections = (data.get("jobAd") or {}).get("sections") or {}
    parts = (
        f"{section.get('title') or ''}\n{html_to_text(section.get('text') or '')}"
        for section in sections.values()
        if isinstance(section, dict) and section.get("text")
    )
    return "\n".join(parts)


def parse_workable(data: Any, company: str) -> list[Job]:
    jobs = []
    for item in data["jobs"]:
        places = [
            ", ".join(part for part in (place.get("city"), place.get("country")) if part)
            for place in item.get("locations") or [item]
        ]
        posted = _date(item.get("published_on"))
        jobs.append(
            Job(
                source="workable",
                title=item["title"],
                company=company,
                provider_id=f"workable:{item['shortcode']}",
                team=item.get("department") or "",
                location=" / ".join(dict.fromkeys(place for place in places if place)),
                url=item["url"],
                description=html_to_text(item.get("description") or ""),
                is_remote=bool(item.get("telecommuting")),
                posted_at=posted.replace(tzinfo=UTC) if posted else None,
            )
        )
    return jobs


class CareerBoards:
    name = "career pages"

    def __init__(self, client: httpx.Client, boards: Iterable[Board]) -> None:
        self._client = client
        self._boards = list(boards)
        self._fetchers: dict[str, Callable[[Board, JobFilter], list[Job]]] = {
            "greenhouse": self._greenhouse,
            "ashby": self._ashby,
            "lever": self._lever,
            "smartrecruiters": self._smartrecruiters,
            "workable": self._workable,
        }

    def __len__(self) -> int:
        return len(self._boards)

    def fetch(self, wanted: JobFilter, report: Report = lambda _: None) -> Sequence[Job]:
        """`report` is called for each company as soon as it was read, on the thread of `fetch`."""
        found: dict[int, list[Job]] = {}
        failed: set[int] = set()
        with ThreadPoolExecutor(max_workers=_AT_ONCE) as pool:
            reads = {
                pool.submit(self._read, board, wanted): place
                for place, board in enumerate(self._boards)
            }
            for read in as_completed(reads):
                board = self._boards[reads[read]]
                try:
                    jobs = read.result()
                    problem = None
                except (SourceError, httpx.HTTPError, KeyError, TypeError, ValueError) as error:
                    jobs = error.jobs if isinstance(error, PartialResult) else []
                    problem = problem_of(error)
                    failed.add(reads[read])
                found[reads[read]] = jobs
                report(
                    Reading(
                        provider=board.provider,
                        name=board.company,
                        listings=len(jobs),
                        problem=problem,
                    )
                )
        # In the order of the list, whoever answered first, so that two searches do the same.
        jobs = [job for place in sorted(found) for job in found[place]]
        if failed:
            raise PartialResult(jobs, [self._boards[place].company for place in sorted(failed)])
        return jobs

    def _read(self, board: Board, wanted: JobFilter) -> list[Job]:
        if board.provider in SITES:
            return SITES[board.provider](self._client, board, wanted)
        return self._fetchers[board.provider](board, wanted)

    def _get(self, url: str, **params: str | int) -> Any:
        response = self._client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def _greenhouse(self, board: Board, wanted: JobFilter) -> list[Job]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board.token}/jobs"
        return [
            j for j in parse_greenhouse(self._get(url, content="true"), board.company) if wanted(j)
        ]

    def _ashby(self, board: Board, wanted: JobFilter) -> list[Job]:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{board.token}"
        return [j for j in parse_ashby(self._get(url), board.company) if wanted(j)]

    def _lever(self, board: Board, wanted: JobFilter) -> list[Job]:
        url = f"https://api.lever.co/v0/postings/{board.token}"
        return [j for j in parse_lever(self._get(url, mode="json"), board.company) if wanted(j)]

    def _workable(self, board: Board, wanted: JobFilter) -> list[Job]:
        """The address is from their help pages: help.workable.com, article 115012771647."""
        url = f"https://www.workable.com/api/accounts/{board.token}"
        data = self._get(url, details="true")
        return [job for job in parse_workable(data, board.company) if wanted(job)]

    def _smartrecruiters(self, board: Board, wanted: JobFilter) -> list[Job]:
        """The list has no descriptions, so those are fetched for wanted jobs only."""
        url = f"{SMARTRECRUITERS}/{board.token}/postings"
        jobs: list[Job] = []
        offset = 0
        while True:
            page = self._get(url, country="pl", limit=_PAGE, offset=offset)
            jobs += [j for j in parse_smartrecruiters(page, board.company) if wanted(j)]
            offset += _PAGE
            if offset >= page["totalFound"]:
                break
        for job in jobs:
            details = self._get(f"{url}/{job.url.rsplit('/', 1)[1]}")
            job.description = parse_smartrecruiters_details(details)
        return jobs
