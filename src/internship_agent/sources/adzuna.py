"""Adzuna, a job search engine whose API allows personal job search. Needs a free key."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import httpx

from ..filters import in_warsaw, mentions_remote
from ..models import Job, SourceProblem
from ..text import html_to_text
from . import JobFilter, SourceError

_URL = "https://api.adzuna.com/v1/api/jobs/pl/search/1"
# One request per word: every request returns results for that word only.
_SEARCHES = (
    "internship", "intern", "trainee", "student", "staż", "stażysta", "praktyki", "praktykant",
)  # fmt: skip


def parse_adzuna(data: Any) -> list[Job]:
    jobs = []
    for item in data["results"]:
        place = item.get("location") or {}
        area = place.get("area") or []
        # Coordinates of a listing that only says "Warszawa" are the middle of the city.
        is_exact = any(in_warsaw(part) for part in area[:-1])
        title, description = html_to_text(item["title"]), html_to_text(item.get("description", ""))
        jobs.append(
            Job(
                source="adzuna",
                title=title,
                company=(item.get("company") or {}).get("display_name") or "",
                provider_id=f"adzuna:{item['id']}" if item.get("id") else "",
                location=", ".join(area) or place.get("display_name") or "",
                url=item["redirect_url"],
                description=description,
                is_remote=mentions_remote(f"{title} {description}"),
                posted_at=datetime.fromisoformat(item["created"]) if item.get("created") else None,
                lat=item.get("latitude") if is_exact else None,
                lon=item.get("longitude") if is_exact else None,
            )
        )
    return jobs


class Adzuna:
    name = "Adzuna"

    def __init__(self, client: httpx.Client, app_id: str, app_key: str) -> None:
        self._client = client
        self._keys = {"app_id": app_id, "app_key": app_key}

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        jobs: list[Job] = []
        for word in _SEARCHES:
            jobs += [job for job in parse_adzuna(self._search(word)) if wanted(job)]
        return jobs

    def _search(self, word: str) -> Any:
        params: dict[str, str | int] = {
            **self._keys,
            "what": word,
            "where": "Warszawa",
            "results_per_page": 50,
            "sort_by": "date",
            "content-type": "application/json",
        }
        # The keys are in the address, and httpx errors quote the address. Never pass those on.
        try:
            response = self._client.get(_URL, params=params)
        except httpx.HTTPError as error:
            raise SourceError(f"Adzuna: {type(error).__name__}") from None
        if response.status_code != 200:
            problem: SourceProblem = "unreachable"
            if response.status_code in {401, 403}:
                problem = "settings"  # a wrong key
            raise SourceError(f"Adzuna: HTTP {response.status_code}", problem)
        return response.json()
