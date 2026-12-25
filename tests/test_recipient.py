"""An application may go only to an address that the company itself gives for applications."""

import pytest

from internship_agent.identity import FIRST_PARTY
from internship_agent.recipient import application_address

JOBS = "jobs@acme.example"


@pytest.fixture
def address(make_job):
    def find(text: str, company: str = "Acme", source: str = "greenhouse") -> str | None:
        return application_address(make_job(description=text, company=company, source=source))

    return find


@pytest.mark.parametrize(
    "text",
    [
        f"Send your CV to {JOBS}",
        f"Please send your CV and cover letter to {JOBS}.",
        f"To apply, email {JOBS} with your resume!",
        f"Apply: {JOBS}",
        f"Applications: {JOBS}",
        f"Send your CV to:\n{JOBS}",
        f"Send your CV to <{JOBS}>.",
        f"Send your CV to Jobs@ACME.example ({JOBS})",
        f"Python and SQL. Submit your application to {JOBS}. We answer within a week.",
        f"Wyślij CV na adres {JOBS}",
        f"Prosimy o przesłanie CV na adres: {JOBS}",
        f"Aplikuj: {JOBS}",
        f"CV proszę wysłać na adres {JOBS}",
        f"Dokumenty można składać pod adresem {JOBS}",
        f"Swoje CV przesyłajcie na {JOBS}",
        f"Zgłoszenia prosimy kierować na adres {JOBS}.",
        f"Swoją aplikację wyślij na {JOBS}. Administrator danych: iod@acme.example",
        f"Send your CV to {JOBS}. Questions about privacy: privacy@acme.example",
    ],
)
def test_an_address_that_the_company_gives_for_applications(address, text: str) -> None:
    assert address(text) == JOBS


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Apply on our website",
        # Mentioned, but nobody asks for an application there.
        JOBS,
        f"Contact: {JOBS}",
        f"Questions? Write to {JOBS}",
        f"Our recruiters only write from {JOBS}",
        f"Pytania prosimy kierować na adres {JOBS}",
        # The opposite is said.
        f"Do not send your CV to {JOBS}",
        f"Please don't apply by writing to {JOBS}",
        f"Applications sent to {JOBS} are not read",
        f"Nie wysyłaj CV na adres {JOBS}",
        f"If you send your CV to {JOBS}, it will be deleted",
        f"We cannot accept applications by email. Send your CV to {JOBS}",
        f"Send your CV to {JOBS}. Applications sent by e-mail will not be considered.",
        f"Nie przyjmujemy zgłoszeń drogą mailową. Wyślij CV: {JOBS}",
        f"Wyślij CV: {JOBS}. Aplikacje przesłane mailem nie będą rozpatrywane.",
        f"Wyślij CV: {JOBS}. Nie rozpatrujemy CV wysłanych e-mailem.",
        f"Send your CV to {JOBS}. We do not accept emailed applications.",
        f"Send your CV to {JOBS}. Email applications are not considered.",
        # Said once so and once otherwise.
        f"Send your CV to {JOBS}. For questions, write to {JOBS}",
        # For somebody else.
        f"If you need an accommodation to apply, email {JOBS}",
        f"Employees send a referral with the CV to {JOBS}",
        f"Agencies: send no unsolicited CVs to {JOBS}",
        "Send your CV to iod@acme.example",
        "Send your CV to privacy@acme.example",
        "Send your CV to no-reply@acme.example",
        "Send your CV to accommodations@acme.example",
        "Wyślij CV na daneosobowe@acme.example",
    ],
)
def test_with_any_doubt_there_is_no_address(address, text: str) -> None:
    assert address(text) is None


def test_two_addresses_are_a_doubt(address) -> None:
    text = f"Send your CV to {JOBS} or, for data roles, send your CV to data@acme.example"
    assert address(text) is None


@pytest.mark.parametrize(
    "mail",
    [
        "jobs@example.com",
        "acme@gmail.com",
        "jobs@acme-careers.example",
        "jobs@acme.evil.example",
        "jobs@acmee.example",
        "jobs@acme.example.evil.org",
        "jobs@notacme.example",
        # The first letter of the domain is a Cyrillic one.
        "jobs@\u0430cme.example",
        "\u0458obs@acme.example",
        "jobs@acme.example@evil.org",
    ],
)
def test_an_address_of_somebody_else_is_refused(address, mail: str) -> None:
    assert address(f"Send your CV to {mail}") is None


@pytest.mark.parametrize(
    ("company", "mail", "is_right"),
    [
        ("Acme Sp. z o.o.", "praca@acme.com.pl", True),
        ("Acme Robotics", "jobs@acmerobotics.example", True),
        ("Acme Robotics", "jobs@acme-robotics.example", True),
        ("Acme Robotics", "jobs@careers.acme.example", True),
        ("Acme Robotics", "jobs@robotics.example", False),
        ("Big Data Company", "jobs@big.example", False),
        ("Big Data Company", "jobs@bigdata.example", True),
        ("XY", "jobs@xy.example", True),
        ("", "jobs@acme.example", False),
        ("---", "jobs@acme.example", False),
    ],
)
def test_the_domain_has_to_be_the_companys(address, company, mail, is_right) -> None:
    assert address(f"Send your CV to {mail}", company) == (mail if is_right else None)


@pytest.mark.parametrize("source", ["adzuna", "alerts", "linkedin", "test", ""])
def test_only_the_companys_own_page_counts(address, source: str) -> None:
    """A search engine or an email can say anything about a company."""
    assert address(f"Send your CV to {JOBS}", source=source) is None


def test_every_source_of_a_company_counts(address) -> None:
    assert len(FIRST_PARTY) >= 8
    for source in FIRST_PARTY:
        assert address(f"Send your CV to {JOBS}", source=source) == JOBS
