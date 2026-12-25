"""Companies with a site of their own, and the rules of those sites. Nothing here is real."""

import httpx
import pytest

from internship_agent.filters import passes
from internship_agent.identity import listing_keys
from internship_agent.models import Job, Reading
from internship_agent.profile import Board
from internship_agent.sources import PartialResult, SourceError, company_sites
from internship_agent.sources.career_boards import CareerBoards, parse_greenhouse, parse_workable
from internship_agent.sources.companies import DEFAULT_BOARDS
from internship_agent.sources.robots import allows


@pytest.fixture(autouse=True)
def pauses(monkeypatch) -> list[float]:
    taken: list[float] = []
    monkeypatch.setattr(company_sites, "sleep", taken.append)
    return taken


def wanted(job: Job) -> bool:
    return passes(job, accept_remote=True)


class Site:
    """Answers with what a test puts in, and remembers what was asked."""

    def __init__(self, robots: str = "User-agent: *\nDisallow: /private/") -> None:
        self.robots = httpx.Response(200, text=robots)
        self.asked: list[httpx.URL] = []

    def answer(self, url: httpx.URL) -> httpx.Response:
        raise NotImplementedError

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        self.asked.append(request.url)
        return self.robots if request.url.path == "/robots.txt" else self.answer(request.url)

    def read(self, provider: str, token: str) -> list[Job]:
        client = httpx.Client(transport=httpx.MockTransport(self))
        board = Board(provider=provider, token=token, company="Acme")
        return company_sites.SITES[provider](client, board, wanted)


# --- robots.txt ---


@pytest.mark.parametrize(
    ("robots", "path", "is_open"),
    [
        ("", "/jobs", True),
        ("User-agent: *\nDisallow:", "/jobs", True),
        ("User-agent: *\nDisallow: /", "/jobs", False),
        ("User-agent: *\nDisallow: /\nAllow: /api/jobs", "/api/jobs/search", True),
        ("User-agent: *\nDisallow: /\nAllow: /api/jobs", "/api/people", False),
        ("User-agent: *\nAllow: /\nDisallow: /api/", "/api/jobs", False),
        ("User-agent: *\nDisallow: /*.json$", "/en/search.json", False),
        ("User-agent: *\nDisallow: /*.json$", "/en/search.json?x", True),
        ("User-agent: *\nDisallow: /jobs\nAllow: /jobs", "/jobs", True),
        ("User-agent: other\nDisallow: /", "/jobs", True),
        ("User-agent: a\nUser-agent: *\nDisallow: /jobs # why", "/jobs", False),
        ("User-agent: *\nAllow: /\n\nUser-agent: Internship-Agent\nDisallow: /", "/jobs", False),
    ],
)
def test_robots(robots: str, path: str, is_open: bool) -> None:
    assert allows(robots, path) is is_open


@pytest.mark.parametrize("provider", ["amazon", "microsoft", "successfactors"])
def test_a_site_that_says_no_is_left_alone(provider: str) -> None:
    site = Site("User-agent: *\nDisallow: /")
    with pytest.raises(SourceError) as caught:
        site.read(provider, "careers.example.com")
    assert caught.value.problem == "forbidden"
    assert [url.path for url in site.asked] == ["/robots.txt"], "nothing else was opened"


def test_without_robots_everything_is_open_but_not_when_the_site_is_down() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(int(r.url.host))))
    company_sites.ask_robots(client, "https://404/jobs")
    for status in ("429", "503"):
        with pytest.raises(httpx.HTTPStatusError):
            company_sites.ask_robots(client, f"https://{status}/jobs")


# --- Amazon and Microsoft ---


class Amazon(Site):
    def answer(self, url: httpx.URL) -> httpx.Response:
        assert url.params["normalized_country_code[]"] == "POL"
        first = int(url.params["offset"])
        titles = ["Software Dev Engineer Intern", "Area Manager"] if first else ["Data Engineer"]
        jobs = [
            {
                "id_icims": f"{first}{number}",
                "title": title,
                "normalized_location": "Warsaw, Mazowieckie, POL",
                "job_path": f"/en/jobs/{first}{number}/{number}",
                "description": "Build <b>tools</b>.",
                "basic_qualifications": "- Python",
                "posted_date": "December  1, 2026",
            }
            for number, title in enumerate(titles)
        ]
        return httpx.Response(200, json={"hits": 102, "jobs": jobs})


def test_amazon_is_read_to_the_last_page() -> None:
    site = Amazon()
    (job,) = site.read("amazon", "POL")
    assert (job.title, job.company) == ("Software Dev Engineer Intern", "Acme")
    assert job.location == "Warsaw, Mazowieckie, Poland"
    assert job.description == "Build tools.\nBasic qualifications\n- Python"
    assert job.posted_at.date().isoformat() == "2026-12-01"
    assert [url.params.get("offset") for url in site.asked] == [None, "0", "100"]


class Microsoft(Site):
    def answer(self, url: httpx.URL) -> httpx.Response:
        if url.path.endswith("position_details"):
            details = {
                "jobDescription": "<p>Write C#.</p>",
                "efcustomTextWorkSite": ["3 days / week in-office"],
            }
            return httpx.Response(200, json={"data": details})
        first = int(url.params["start"])
        names = ["Principal Engineer", "Software Engineering: Intern"]
        item = {
            "id": 100 + first,
            "name": names[first],
            "locations": ["Poland, Warsaw"],
            "positionUrl": f"/careers/job/{100 + first}",
            "workLocationOption": "hybrid",
            "postedTs": 1_796_000_000,
        }
        return httpx.Response(200, json={"data": {"positions": [item], "count": 2}})


def test_microsoft_is_read_slowly_and_only_wanted_jobs_are_opened(pauses) -> None:
    site = Microsoft()
    (job,) = site.read("microsoft", "Poland")
    assert (job.title, job.workplace) == ("Software Engineering: Intern", "hybrid")
    assert job.description == "Write C#.\nWork site\n3 days / week in-office"
    assert [url.path.rsplit("/")[-1] for url in site.asked] == [
        "robots.txt", "search", "search", "position_details",
    ]  # fmt: skip
    assert min(pauses) >= 3


# --- SAP SuccessFactors ---

PAGE = """<html><head><title>no</title></head><body itemscope itemtype="http://schema.org/JobPosting">
<h1><span itemprop="title">Praktykant <b>IT</b> &amp; Data</span></h1>
{places}
<meta itemprop="datePosted" content="Tue Dec 01 00:00:00 UTC 2026">
<meta itemprop="validThrough" content="Wed Jun 30 00:00:00 UTC 2027">
<span itemprop="description"><p>Python<p>SQL <br/> and <span>Git</span></span>
<p>Similar jobs: Senior Java</p></body></html>"""
PLACE = """<span itemprop="jobLocation"><span itemprop="address">
<meta itemprop="{name}" content="{value}"></span></span>"""


class SuccessFactors(Site):
    def __init__(self, *links: str, gone: tuple[str, ...] = (), places: str = "") -> None:
        super().__init__()
        self.links, self.gone = links, gone
        self.places = places or PLACE.format(name="streetAddress", value="Warszawa, PL, 00-124")

    def answer(self, url: httpx.URL) -> httpx.Response:
        if url.path == "/sitemap.xml":
            return httpx.Response(200, text="".join(f"<loc>{x}</loc>" for x in self.links))
        if any(part in url.path for part in self.gone):
            return httpx.Response(404)
        return httpx.Response(200, text=PAGE.replace("{places}", self.places))


HOST = "careers.example.com"
INTERN = f"https://{HOST}/job/Warszawa-Praktykant-IT-00-124/1/"


def test_only_promising_pages_of_the_same_site_are_opened() -> None:
    site = SuccessFactors(
        INTERN,
        f"https://{HOST}/job/Warszawa-Senior-Java-Developer-00-124/2/",
        f"https://{HOST}/job/London-IT-Intern-E14-5EY/3/",
        "https://elsewhere.example.com/job/Warszawa-IT-Intern-00-124/4/",
        f"https://{HOST}/job/Warszawa-Data-Intern-00-124/5/",
        f"https://{HOST}/content/Students/",
        gone=("/5/",),
    )
    (job,) = site.read("successfactors", HOST)
    assert [url.path for url in site.asked if url.path.startswith("/job/")] == [
        "/job/Warszawa-Praktykant-IT-00-124/1/",
        "/job/Warszawa-Data-Intern-00-124/5/",
    ]
    assert (job.title, job.location) == ("Praktykant IT & Data", "Warszawa, PL")
    assert job.description == "Python\nSQL\nand Git"
    assert (job.posted_at.date().isoformat(), job.closes_at.date().isoformat()) == (
        "2026-12-01", "2027-06-30",
    )  # fmt: skip
    assert job.provider_id == f"successfactors:{HOST}:1"


def test_a_page_with_several_places_names_all_of_them() -> None:
    """The first place of a real listing was Wrocław, and Warsaw came second."""
    places = PLACE.format(name="streetAddress", value="Wrocław, PL, 50-086") + PLACE.format(
        name="addressLocality", value="Warszawa"
    )
    (job,) = SuccessFactors(INTERN, places=places).read("successfactors", HOST)
    assert job.location == "Wrocław, PL / Warszawa"


def test_a_site_with_too_many_pages_is_read_in_part(monkeypatch) -> None:
    monkeypatch.setattr(company_sites, "_MOST_OPENED", 1)
    site = SuccessFactors(INTERN, INTERN.replace("/1/", "/2/"))
    with pytest.raises(PartialResult) as caught:
        site.read("successfactors", HOST)
    assert (len(caught.value.jobs), caught.value.problem) == (1, "partial")


def test_an_empty_list_of_pages_is_a_changed_site() -> None:
    with pytest.raises(ValueError, match="without links"):
        SuccessFactors().read("successfactors", HOST)


# --- Workable, and what every company reports ---


def test_workable_names_every_place() -> None:
    item = {
        "title": "QA Intern",
        "shortcode": "AB12CD34EF",
        "url": "https://apply.workable.com/j/AB12CD34EF",
        "published_on": "2026-12-01",
        "department": None,
        "telecommuting": False,
        "city": "Poznań",
        "country": "Poland",
        "description": "<p>Test</p>",
    }
    places = [{"city": "Poznań", "country": "Poland"}, {"city": "Warsaw", "country": "Poland"}]
    one, two = parse_workable({"jobs": [item, item | {"locations": places}]}, "Acme")
    assert (one.location, two.location) == ("Poznań, Poland", "Poznań, Poland / Warsaw, Poland")
    assert (one.description, one.provider_id) == ("Test", "workable:AB12CD34EF")


def test_greenhouse_says_until_when_one_can_apply() -> None:
    item = {
        "title": "Intern",
        "absolute_url": "https://example.com",
        "location": {"name": "Warsaw"},
        "content": "",
        "application_deadline": "2027-01-31T23:59:00-05:00",
    }
    dated, open_ended = parse_greenhouse(
        {"jobs": [item, item | {"application_deadline": None}]}, "Acme"
    )
    assert dated.closes_at.date().isoformat() == "2027-01-31"
    assert open_ended.closes_at is None


def test_every_company_reports_how_it_went() -> None:
    answers = {
        "good": httpx.Response(200, json={"jobs": []}),
        "refuses": httpx.Response(403),
        "gone": httpx.Response(404),
        "down": httpx.Response(500),
        "new": httpx.Response(200, json={"vacancies": []}),
        "page": httpx.Response(200, text="<html>Please sign in</html>"),
    }

    def respond(request: httpx.Request) -> httpx.Response:
        return answers[request.url.path.split("/")[3]]

    boards = [Board(provider="greenhouse", token=name, company=name) for name in answers]
    seen: list[Reading] = []
    with pytest.raises(PartialResult, match="refuses, gone, down, new, page"):
        CareerBoards(httpx.Client(transport=httpx.MockTransport(respond)), boards).fetch(
            wanted, seen.append
        )
    assert {reading.name: reading.problem for reading in seen} == {
        "good": None,
        "refuses": "refused",
        "gone": "missing",
        "down": "unreachable",
        "new": "changed",
        "page": "changed",
    }


# --- The list of companies ---


def test_the_list_has_no_company_twice() -> None:
    pages = [(board.provider, board.token.lower()) for board in DEFAULT_BOARDS]
    names = [board.company for board in DEFAULT_BOARDS]
    assert len(set(pages)) == len(pages)
    assert len(set(names)) == len(names)


def test_the_address_of_a_site_is_checked() -> None:
    Board(provider="successfactors", token="careers.example.com", company="Acme")
    for token in ("https://careers.example.com", "careers.example.com/jobs", "acme"):
        with pytest.raises(ValueError, match="address of the site"):
            Board(provider="successfactors", token=token, company="Acme")


@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("https://apply.workable.com/acme/j/AB12CD34EF/", "workable:AB12CD34EF"),
        ("https://www.amazon.jobs/en/jobs/3021456/intern", "amazon:3021456"),
        ("https://apply.careers.microsoft.com/careers/job/1970393556", "microsoft:1970393556"),
    ],
)
def test_a_link_from_elsewhere_names_the_same_listing(make_job, url: str, key: str) -> None:
    keys = listing_keys(make_job(source="linkedin.com alert", url=url))
    own = listing_keys(make_job(source=key.split(":")[0], provider_id=key, url="https://x.example"))
    assert own[0] in keys
