import email
import email.policy
import imaplib
from typing import ClassVar

import httpx
import pytest

from internship_agent.filters import passes
from internship_agent.profile import Board
from internship_agent.sources import SourceError
from internship_agent.sources.adzuna import Adzuna, parse_adzuna
from internship_agent.sources.career_boards import (
    CareerBoards,
    PartialResult,
    parse_ashby,
    parse_greenhouse,
    parse_lever,
    parse_smartrecruiters,
)
from internship_agent.sources.email_alerts import EmailAlerts, parse_alert

GREENHOUSE = {
    "jobs": [
        {
            "title": "Software Engineer Intern",
            "location": {"name": "Warsaw"},
            "absolute_url": "https://example.com/gh/1",
            "content": "&lt;p&gt;Python &amp;amp; SQL&lt;/p&gt;",
            "first_published": "2026-12-10T15:24:47-05:00",
        }
    ]
}
ASHBY = {
    "jobs": [
        {
            "title": "Data Intern",
            "location": "Berlin",
            "secondaryLocations": [{"location": "PL-Warsaw"}],
            "isRemote": None,
            "jobUrl": "https://example.com/ashby/1",
            "descriptionPlain": "Spark",
            "publishedAt": "2026-10-12T08:12:25.967+00:00",
        },
        {"title": "Hidden Intern", "isListed": False, "location": "Warsaw", "jobUrl": "x"},
    ]
}
LEVER = [
    {
        "text": "Backend Intern",
        "categories": {"location": "London", "allLocations": ["London", "Warsaw, Poland"]},
        "hostedUrl": "https://example.com/lever/1",
        "descriptionPlain": "About us",
        "lists": [{"text": "You need", "content": "<li>Python</li><li>Git</li>"}],
        "additionalPlain": "",
        "createdAt": 1786469891368,
        "workplaceType": "hybrid",
    }
]


def wanted(job) -> bool:
    return passes(job, accept_remote=True)


def test_greenhouse() -> None:
    (job,) = parse_greenhouse(GREENHOUSE, "Acme")
    assert (job.title, job.company, job.description) == (
        "Software Engineer Intern",
        "Acme",
        "Python & SQL",
    )
    assert wanted(job)


def test_every_opening_keeps_the_id_and_team_of_its_hiring_system() -> None:
    departments = [{"id": 1, "name": "Data"}]
    greenhouse = {"jobs": [{**GREENHOUSE["jobs"][0], "id": 844, "departments": departments}]}
    ashby = {"jobs": [{**ASHBY["jobs"][0], "id": "ab-1", "department": "R&D", "team": "Search"}]}
    lever = [{**LEVER[0], "id": "cd-2", "categories": {"team": "Infra", "location": "Warsaw"}}]
    smart = {
        "content": [
            {
                "id": "7440",
                "name": "Staż",
                "company": {"identifier": "Acme"},
                "department": {"label": "IT"},
            }
        ]
    }
    jobs = [
        *parse_greenhouse(greenhouse, "Acme"),
        *parse_ashby(ashby, "Acme"),
        *parse_lever(lever, "Acme"),
        *parse_smartrecruiters(smart, "Acme"),
        *parse_adzuna({"results": [{**adzuna_item(["Warszawa"]), "id": "501"}]}),
    ]
    assert [(job.provider_id, job.team) for job in jobs] == [
        ("greenhouse:844", "Data"),
        ("ashby:ab-1", "Search"),
        ("lever:cd-2", "Infra"),
        ("smartrecruiters:7440", "IT"),
        ("adzuna:501", ""),
    ]


def test_ashby_uses_every_office_and_hides_unlisted_jobs() -> None:
    (job,) = parse_ashby(ASHBY, "Acme")
    assert job.location == "Berlin / PL-Warsaw"
    assert wanted(job)


def test_lever_joins_the_sections() -> None:
    (job,) = parse_lever(LEVER, "Acme")
    assert job.description == "About us\nYou need\nPython\nGit"
    assert wanted(job)


def boards_client() -> httpx.Client:
    def respond(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "greenhouse" in request.url.host:
            return httpx.Response(200, json=GREENHOUSE)
        if "ashby" in request.url.host:
            return httpx.Response(503)
        if path.endswith("/postings"):
            offset = int(request.url.params["offset"])
            title = "Płatny staż IT" if offset else "Accountant"
            item = {
                "id": f"{offset}1",
                "name": title,
                "company": {"identifier": "Acme"},
                "location": {"city": "Warszawa", "country": "pl"},
            }
            return httpx.Response(200, json={"content": [item], "totalFound": 101})
        sections = {"qualifications": {"title": "Wymagania", "text": "<p>Python</p>"}}
        assert path.endswith("/1001"), "details are fetched only for the internship"
        return httpx.Response(200, json={"jobAd": {"sections": sections}})

    return httpx.Client(transport=httpx.MockTransport(respond))


def test_smartrecruiters_reads_all_pages_and_details() -> None:
    board = Board(provider="smartrecruiters", token="Acme", company="Acme")
    (job,) = CareerBoards(boards_client(), [board]).fetch(wanted)
    assert job.title == "Płatny staż IT"
    assert job.description == "Wymagania\nPython"


def test_one_broken_board_does_not_hide_the_others() -> None:
    boards = [
        Board(provider="ashby", token="down", company="Down Inc"),
        Board(provider="greenhouse", token="acme", company="Acme"),
    ]
    with pytest.raises(PartialResult, match="Down Inc") as caught:
        CareerBoards(boards_client(), boards).fetch(wanted)
    assert [job.company for job in caught.value.jobs] == ["Acme"]


def adzuna_item(area: list[str]) -> dict:
    return {
        "title": "<strong>Intern</strong> Python",
        "company": {"display_name": "Acme"},
        "location": {"display_name": area[-1], "area": area},
        "redirect_url": "https://example.com/adzuna/1",
        "description": "Praca zdalna",
        "created": "2026-12-20T10:00:00Z",
        "latitude": 52.2,
        "longitude": 21.0,
    }


def test_adzuna_ignores_city_centre_coordinates() -> None:
    (vague,) = parse_adzuna({"results": [adzuna_item(["Polska", "Mazowieckie", "Warszawa"])]})
    (exact,) = parse_adzuna({"results": [adzuna_item(["Polska", "Warszawa", "Mokotów"])]})
    assert vague.title == "Intern Python"
    assert vague.is_remote
    assert vague.lat is None
    assert exact.lat == 52.2


@pytest.mark.parametrize("failure", ["status", "network"])
def test_adzuna_errors_never_contain_the_keys(failure: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if failure == "network":
            raise httpx.ConnectError(f"cannot reach {request.url}", request=request)
        return httpx.Response(401, json={})

    client = httpx.Client(transport=httpx.MockTransport(respond))
    with pytest.raises(SourceError) as caught:
        Adzuna(client, "id-123", "SECRET").fetch(wanted)
    assert "SECRET" not in str(caught.value)
    assert caught.value.problem == ("settings" if failure == "status" else "unreachable")
    assert caught.value.__cause__ is None


ALERT = """From: LinkedIn <jobalerts-noreply@linkedin.com>
Subject: 3 new jobs
MIME-Version: 1.0
Content-Type: text/html; charset=utf-8

<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/1?otpToken=LOGIN">Python Intern</a>
</td></tr><tr><td>Acme · Warsaw</td></tr></table>
<a href="https://www.linkedin.com/comm/jobs/view/2">Senior Developer</a>
<a href="https://www.linkedin.com/comm/jobs/search">See all internship jobs</a>
<a href="http://insecure.example.com">Java Intern</a>
"""


def test_alert_email_keeps_only_internship_links() -> None:
    (job,) = parse_alert(email.message_from_bytes(ALERT.encode(), policy=email.policy.default))
    assert job.title == "Python Intern"
    assert "Acme · Warsaw" in job.description
    assert job.source == "linkedin.com alert"
    assert job.url == "https://www.linkedin.com/comm/jobs/view/1", "the sign-in token is removed"


class FakeInbox:
    calls: ClassVar[list[tuple]] = []

    def __init__(self, *_: object, **__: object) -> None: ...

    def __enter__(self) -> "FakeInbox":
        return self

    def __exit__(self, *_: object) -> None: ...

    def login(self, address: str, password: str) -> None:
        if password != "right":
            raise imaplib.IMAP4.error("Invalid credentials")

    def select(self, *args: object, **options: object) -> tuple[str, list[bytes]]:
        self.calls.append(("select", options))
        return "OK", [b"1"]

    def search(self, _: None, *criteria: str) -> tuple[str, list[bytes]]:
        return "OK", [b"7" if "linkedin" in criteria[1] else b""]

    def fetch(self, number: str, what: str) -> tuple[str, list]:
        self.calls.append(("fetch", number, what))
        return "OK", [(b"7", ALERT.encode()), b")"]


def test_inbox_is_only_read(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeInbox.calls = []
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeInbox)
    jobs = EmailAlerts("a@example.com", "right").fetch(wanted)
    assert [job.title for job in jobs] == ["Python Intern"]
    assert ("select", {"readonly": True}) in FakeInbox.calls
    assert ("fetch", "7", "(BODY.PEEK[]<0.500000>)") in FakeInbox.calls


def test_wrong_gmail_password_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeInbox)
    with pytest.raises(SourceError, match="Gmail"):
        EmailAlerts("a@example.com", "wrong").fetch(wanted)


def test_the_source_says_where_the_work_happens() -> None:
    lever = [{**LEVER[0], "workplaceType": kind} for kind in ("remote", "hybrid", "onsite", "new")]
    ashby = [{**ASHBY["jobs"][0], "workplaceType": kind} for kind in ("Hybrid", "OnSite", None)]
    places = [{"remote": True}, {"hybrid": True}, {}]
    company = {"identifier": "Acme"}
    smart = [{"id": "1", "name": "S", "company": company, "location": place} for place in places]
    jobs = [
        *parse_lever(lever, "Acme"),
        *parse_ashby({"jobs": ashby}, "Acme"),
        *parse_smartrecruiters({"content": smart}, "Acme"),
    ]
    assert [job.workplace for job in jobs] == [
        "remote", "hybrid", "office", None, "hybrid", "office", None, None, "hybrid", None,
    ]  # fmt: skip
    assert [job.is_remote for job in jobs[-3:]] == [True, False, False]
