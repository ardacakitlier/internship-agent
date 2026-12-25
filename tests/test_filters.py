import pytest

from internship_agent.filters import is_internship_title, is_reachable, passes


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineer Intern AI/ML - Warsaw (2027)",
        "Paid Internship in AI Application Team (f/m)",
        "Płatny staż w dziale IT - .NET developer (k/m)",
        "Stażysta / Stażystka Java",
        "Praktyki studenckie - Data Science",
        "Praktykant ds. IT",
        "Graduate Trainee, Engineering",
        "Working Student - Backend",
        "Student - QA / Software Testing",
        "Tester manualny (student)",
        "Studentka / Student IT Support",
        "Praca dla studentów - helpdesk",
        "Program stażowy: analiza danych i SQL",
        "Letnie praktyki w cyberbezpieczeństwie",
        "Uczestnik praktyk - Business Intelligence",
        "Summer Program 2027 - Technology",
        "Summer Analyst, Engineering",
        "Student Program - Cloud & DevOps",
        "IT Apprentice",
        "Technical Support Placement Student",
        "Off-Cycle Internship, Data",
        "Spring Week - Software Engineering",
    ],
)
def test_recognises_internships(title: str) -> None:
    assert is_internship_title(title)


@pytest.mark.parametrize(
    "title",
    [
        "Internal Auditor",
        "International Sales Manager",
        "Senior Python Developer",
        "Internship Program Manager",
        "Koordynator praktyk studenckich",
        "Stażowy",
        "Student Success Manager",
        "Student Recruitment Specialist",
        "Senior Engineer, Student Tools",
        "Mentor stażystów",
        "Opiekun praktykantów",
        "Junior Software Engineer",
        "Graduate Software Engineer",
        "Staż pracy min. 2 lata - programista",
    ],
)
def test_ignores_other_jobs(title: str) -> None:
    assert not is_internship_title(title)


def test_years_of_experience_is_not_an_internship(make_job) -> None:
    job = make_job(title="Python Developer", description="Wymagany staż pracy min. 3 lata")
    assert not passes(job, accept_remote=True)


@pytest.mark.parametrize(
    ("location", "is_remote", "expected"),
    [
        ("PL-Warsaw-Lixa C", False, True),
        ("Kraków / Warszawa", False, True),
        ("Kraków", False, False),
        ("Remote", True, True),
        ("Remote - Poland", True, True),
        ("Remote (EMEA)", True, True),
        ("Remote - USA", True, False),
        ("New York", True, False),
        ("", True, True),
        ("Poland", False, True),
        ("Polska", False, True),
        ("Poland, Multiple Locations, Multiple Locations", False, True),
        ("Berlin / Poland", False, True),
        ("Kraków, Poland", False, False),
        ("Poland, Gdańsk", False, False),
    ],
)
def test_reachable_places(make_job, location: str, is_remote: bool, expected: bool) -> None:
    job = make_job(location=location, is_remote=is_remote)
    assert is_reachable(job, accept_remote=True) is expected


def test_hybrid_work_elsewhere_is_not_remote(make_job) -> None:
    """A source can mark it as both, but its office days are in that city."""
    job = make_job(location="Kraków, Poland", is_remote=True)
    assert is_reachable(job, accept_remote=True)
    for place in ("hybrid", "office"):
        there = job.model_copy(update={"workplace": place})
        assert not is_reachable(there, accept_remote=True)
        assert is_reachable(there.model_copy(update={"location": "Warszawa"}), accept_remote=True)


def test_remote_can_be_switched_off(make_job) -> None:
    assert not is_reachable(make_job(location="Remote", is_remote=True), accept_remote=False)
