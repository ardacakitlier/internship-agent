"""Company career pages, through the public APIs their hiring systems offer. No keys needed."""

import html
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

import httpx

from ..filters import mentions_remote
from ..models import Job, Workplace
from ..profile import Board
from ..text import html_to_text
from . import JobFilter, SourceError

# Companies that had open jobs in Warsaw when this list was made (December 2026).
# Add your own under extra_boards in private/profile.yaml.
DEFAULT_BOARDS: tuple[Board, ...] = tuple(
    Board(provider=provider, token=token, company=company)  # type: ignore[arg-type]
    for provider, token, company in (
        ("ashby", "elevenlabs", "ElevenLabs"),
        ("ashby", "snowflake", "Snowflake"),
        ("ashby", "zowie", "Zowie"),
        ("greenhouse", "asana", "Asana"),
        ("greenhouse", "hellofresh", "HelloFresh"),
        ("greenhouse", "lyft", "Lyft"),
        ("greenhouse", "mongodb", "MongoDB"),
        ("greenhouse", "okta", "Okta"),
        ("greenhouse", "point72", "Point72"),
        ("greenhouse", "purestorage", "Pure Storage"),
        ("greenhouse", "sumup", "SumUp"),
        ("greenhouse", "wolt", "Wolt"),
        ("lever", "palantir", "Palantir"),
        ("lever", "veeva", "Veeva"),
        ("smartrecruiters", "BoschGroup", "Bosch"),
        ("smartrecruiters", "CDPROJEKTRED", "CD PROJEKT RED"),
        ("smartrecruiters", "DeliveryHero", "Delivery Hero"),
        ("smartrecruiters", "HMGroup", "H&M Group"),
        ("smartrecruiters", "PeopleCanFly", "People Can Fly"),
        ("smartrecruiters", "SGS", "SGS"),
    )
)

SMARTRECRUITERS = "https://api.smartrecruiters.com/v1/companies"
_PAGE = 100


def _id(provider: str, item: Any) -> str:
    return f"{provider}:{item['id']}" if item.get("id") else ""


def _date(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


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
        }

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        jobs: list[Job] = []
        failed: list[str] = []

        def read(board: Board) -> list[Job] | None:
            try:
                return self._fetchers[board.provider](board, wanted)
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                return None

        with ThreadPoolExecutor(max_workers=6) as pool:
            for board, found in zip(self._boards, pool.map(read, self._boards), strict=True):
                if found is None:
                    failed.append(board.company)
                else:
                    jobs += found
        if failed:
            raise PartialResult(jobs, failed)
        return jobs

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


class PartialResult(SourceError):
    """Some boards failed. The jobs from the others are still used."""

    def __init__(self, jobs: list[Job], failed: list[str]) -> None:
        super().__init__(", ".join(failed))
        self.jobs = jobs
