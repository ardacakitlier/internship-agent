from datetime import UTC, datetime

import pytest

from internship_agent.identity import canonical_link, contradict, listing_keys

ASHBY = "https://jobs.ashbyhq.com/acme/"
UUID_A = "418a8f32-1658-47d9-9450-ed3a6e947215"
UUID_B = "cffe3bcc-9a6c-41ef-b35c-379be6966fb9"


@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("https://www.asana.com/jobs/apply/8443383?gh_jid=8443383", "greenhouse:8443383"),
        ("https://boards.greenhouse.io/acme/jobs/836?gh_src=x", "greenhouse:836"),
        ("https://job-boards.greenhouse.io/acme/jobs/836", "greenhouse:836"),
        (f"{ASHBY}{UUID_A}/application", f"ashby:{UUID_A}"),
        (f"https://jobs.lever.co/acme/{UUID_B}", f"lever:{UUID_B}"),
        ("https://jobs.smartrecruiters.com/Acme/7440-intern", "smartrecruiters:7440"),
        ("https://www.adzuna.pl/land/ad/501?se=abc", "adzuna:501"),
        ("https://www.linkedin.com/comm/jobs/view/4100", "linkedin:4100"),
        ("https://pl.linkedin.com/jobs/view/python-intern-at-acme-4100", "linkedin:4100"),
        ("https://pl.indeed.com/rc/clk/dl?jk=0a1b&from=ja", "indeed:0a1b"),
        ("https://www.pracuj.pl/praca/staz-it,oferta,1003?s=1", "pracuj:1003"),
        ("https://www.olx.pl/oferta/praca/staz-CID4-ID9xYz.html", "olx:9xYz"),
    ],
)
def test_ids_are_read_out_of_known_links(make_job, url: str, key: str) -> None:
    assert listing_keys(make_job(url=url))[0] == key


def test_the_id_from_the_api_wins_over_the_link(make_job) -> None:
    job = make_job(url="https://acme.example/careers", provider_id="greenhouse:9")
    assert listing_keys(job)[0] == "greenhouse:9"


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("https://www.acme.example/jobs/1/", "http://acme.example/jobs/1"),
        ("https://acme.example/1?utm_source=a&id=7", "https://acme.example/1?id=7&gclid=b"),
        ("https://acme.example/1#apply", "https://acme.example/1"),
    ],
)
def test_links_to_one_page_are_equal(a: str, b: str) -> None:
    assert canonical_link(a) == canonical_link(b)


def test_a_parameter_that_selects_the_job_is_kept() -> None:
    assert canonical_link("https://a.example/job?id=1") != canonical_link(
        "https://a.example/job?id=2"
    )


def test_a_broken_link_does_not_stop_the_search(store, make_job) -> None:
    assert store.add_job(make_job(url="https://[broken", company=""))


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ({"team": "Data"}, {"team": "Security"}, True),
        ({"team": "Data"}, {"team": ""}, False),
        ({"location": "Warszawa"}, {"location": "Kraków"}, True),
        ({"location": "Warsaw / Berlin"}, {"location": "Polska, Warszawa, Wola"}, False),
        ({"description": "Summer 2027"}, {"description": "Winter 2027"}, True),
        ({"description": "Lato 2027"}, {"description": "Our Summer Internship 2027"}, False),
        ({"description": "Summer 2027. Graduating in Spring 2028."}, {"description": ""}, False),
        # A search engine cuts the text, so it can only mention fewer periods.
        (
            {"description": "Summer 2027. Graduating in Spring 2028."},
            {"description": "Summer 2027. Gradu…"},
            False,
        ),
        (
            {"posted_at": datetime(2026, 1, 10, tzinfo=UTC)},
            {"posted_at": datetime(2027, 1, 10)},
            True,
        ),
        (
            {"posted_at": datetime(2026, 12, 1, tzinfo=UTC)},
            {"posted_at": datetime(2026, 12, 20)},
            False,
        ),
    ],
)
def test_contradictions(make_job, first: dict, second: dict, expected: bool) -> None:
    a, b = make_job(**first), make_job(**second)
    assert contradict(a, b) is expected
    assert contradict(b, a) is expected


def ashby(make_job, uuid: str, **changes):
    return make_job(source="ashby", url=f"{ASHBY}{uuid}", **changes)


def adzuna(make_job, number: int, **changes):
    url = f"https://www.adzuna.pl/land/ad/{number}"
    return make_job(source="adzuna", url=url, provider_id=f"adzuna:{number}", **changes)


def test_one_title_with_two_ids_is_two_openings(store, make_job) -> None:
    jobs = [ashby(make_job, UUID_A, team="Data"), ashby(make_job, UUID_B, team="Security")]
    assert store.add_jobs(jobs) == 2
    assert store.add_jobs(jobs) == 0
    assert [stored.job.team for stored in store.jobs("new")] == ["Data", "Security"]


def test_an_edited_title_or_link_is_still_the_same_listing(store, make_job) -> None:
    assert store.add_job(ashby(make_job, UUID_A))
    assert not store.add_job(ashby(make_job, UUID_A, title="Python Intern (hybrid)"))
    assert not store.add_job(make_job(source="ashby", url=f"{ASHBY}{UUID_A}?utm_source=x"))


@pytest.mark.parametrize("boards_first", [True, False])
def test_copy_on_a_search_engine_is_not_offered_again(store, make_job, boards_first) -> None:
    pair = [ashby(make_job, UUID_A), adzuna(make_job, 501)]
    days = pair if boards_first else pair[::-1]
    assert [store.add_job(job) for job in days] == [True, False]
    assert [store.add_job(job) for job in pair] == [False, False]


def test_copies_of_two_openings_are_paired_one_to_one(store, make_job) -> None:
    copies = [adzuna(make_job, 501), adzuna(make_job, 502)]
    openings = [ashby(make_job, UUID_A), ashby(make_job, UUID_B)]
    assert store.add_jobs([*copies, *openings]) == 2
    assert {stored.job.source for stored in store.jobs("new")} == {"ashby"}
    assert store.add_job(adzuna(make_job, 503)), "a third id is a third opening"


def test_no_opening_is_hidden_behind_an_unclear_copy(store, make_job) -> None:
    """The copy came first and could be either opening, so both must still be shown."""
    store.add_job(adzuna(make_job, 501))
    assert store.add_jobs([ashby(make_job, UUID_A), ashby(make_job, UUID_B)]) == 2


def test_next_year_is_a_new_opening(store, make_job) -> None:
    store.add_job(ashby(make_job, UUID_A, posted_at=datetime(2026, 1, 10, tzinfo=UTC)))
    copy = adzuna(make_job, 501, posted_at=datetime(2027, 1, 12, tzinfo=UTC))
    assert store.add_job(copy)


def test_a_general_careers_page_does_not_merge_its_jobs(store, make_job) -> None:
    page = "https://acme.example/careers"
    jobs = [make_job(title=t, url=page, company="") for t in ("Java Intern", "Data Intern")]
    assert store.add_jobs(jobs) == 2
