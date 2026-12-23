"""The content of a CV: what the student wrote, in another order, and never more than that."""

import random
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from internship_agent.assistant import RuleAssistant
from internship_agent.cv import (
    CvDetails,
    CvDocument,
    advise,
    compose,
    fit,
    load_details,
    not_in_profile,
    tailor,
)
from internship_agent.cv_pdf import count_pages
from internship_agent.profile import Profile, load_profile
from internship_agent.skills import CATALOGUE, StudentSkills

DETAILS = CvDetails.model_validate(
    {
        "title": "Computer Science student",
        "experience": [
            {"role": "Tutor", "organisation": "School", "when": "2026", "points": ["Taught maths"]},
            {"role": "IT assistant", "when": "2025", "skills": ["Python"], "points": ["Scripts"]},
        ],
        "projects": [
            {"name": "Budget Bot", "description": "a chat bot", "skills": ["Python", "Docker"]},
            {"name": "tile quest", "when": "2025", "points": ["Built the game loop"]},
            {"name": "Site", "description": "a portfolio", "url": "github.com/alex/site"},
        ],
        "certificates": ["Example Cloud Basics"],
    }
)


@pytest.fixture
def student(profile) -> Profile:
    projects = [
        {"name": "Tile Quest", "description": "a puzzle game in JavaScript.", "url": ""},
        {"name": "Old Page", "description": "my first page"},
    ]
    values = {"projects": projects, "links": {"github": "https://www.github.com/alex/"}}
    return Profile.model_validate(profile.model_dump() | values)


@pytest.fixture
def document(student) -> CvDocument:
    return compose(student, DETAILS)


def pieces(document: CvDocument) -> Counter[str]:
    """Every line of a CV, in any order."""
    found: Counter[str] = Counter()

    def collect(value: object) -> None:
        if isinstance(value, dict):
            for part in value.values():
                collect(part)
        elif isinstance(value, list):
            for part in value:
                collect(part)
        elif value:
            found[str(value)] += 1

    collect(document.model_dump())
    return found


def tailored(document: CvDocument, student: Profile, job, pages=lambda _: 1) -> CvDocument:
    skills = StudentSkills(student.skills)
    needs = skills.needs(job)
    return fit(tailor(document, needs, skills), needs, skills, pages).document


def test_the_profile_alone_makes_a_cv(profile) -> None:
    document = compose(profile, CvDetails())
    assert document.title == "CS student"
    assert document.education.when == "Year 2"
    assert document.languages == ["English (B2)", "Polish (A2)"]
    assert [one.text for one in document.contact] == ["alex@example.com", "+48 000 000 000"]
    assert document.experience == []


def test_details_belong_to_the_project_with_the_same_name(document) -> None:
    names = [project.title for project in document.projects]
    assert names == ["Budget Bot", "Tile Quest", "Site", "Old Page"], "the student's order first"
    game = document.projects[1]
    assert (game.text, game.when, game.points) == (
        "A puzzle game in JavaScript.", "2025", ["Built the game loop"],
    )  # fmt: skip


def test_only_web_addresses_become_links(student) -> None:
    links = {"github": "https://www.github.com/alex/", "site": "alex.example", "x": "javascript:a"}
    changed = Profile.model_validate(student.model_dump() | {"links": links})
    contact = {one.kind: (one.text, one.url) for one in compose(changed, DETAILS).contact}
    assert contact["github"] == ("github.com/alex", "https://www.github.com/alex/")
    assert contact["site"] == ("alex.example", "https://alex.example")
    assert contact["x"] == ("javascript:a", ""), "shown as text, but nothing to click"
    assert compose(changed, DETAILS).projects[2].url == "https://github.com/alex/site"


def test_mistakes_in_the_file_are_not_ignored(tmp_path) -> None:
    path = tmp_path / "cv.yaml"
    assert load_details(path) == CvDetails(), "the file is optional"
    path.write_text("experiences: []", encoding="utf-8")
    with pytest.raises(ValidationError):
        load_details(path)
    path.write_text("", encoding="utf-8")
    assert load_details(path) == CvDetails()
    path.write_text("projects: [{name: A, when: 2025}]", encoding="utf-8")
    assert load_details(path).projects[0].when == "2025", "YAML reads a year as a number"


def test_the_example_can_be_copied() -> None:
    root = Path(__file__).parents[1]
    profile = load_profile(root / "profile.example.yaml")
    document = compose(profile, load_details(root / "cv.example.yaml"))
    assert [project.title for project in document.projects] == ["Tile Quest", "Budget Bot"]
    assert document.projects[0].skills == ["JavaScript"]
    assert document.projects[0].text, "the description still comes from the profile"
    assert count_pages(document) == 1


def test_what_the_listing_asks_for_comes_first(document, student, make_job) -> None:
    job = make_job(title="Intern", description="You know SQL and JavaScript. Docker is a plus.")
    cv = tailored(document, student, job)
    assert cv.skills == ["SQL", "Python"]
    names = [project.title for project in cv.projects]
    assert names == ["Tile Quest", "Budget Bot", "Site", "Old Page"]
    assert cv.experience == document.experience, "jobs stay in the order of time"


def test_projects_that_do_not_matter_make_room(document, student, make_job) -> None:
    job = make_job(description="You know Python.")
    skills = StudentSkills(student.skills)
    needs = skills.needs(job)

    def shorter_than(most: int):
        return lambda cv: 1 if len(cv.projects) <= most else 2

    ordered = tailor(document, needs, skills)
    assert fit(ordered, needs, skills, shorter_than(4)).left_out == []
    fitted = fit(ordered, needs, skills, shorter_than(2))
    assert fitted.left_out == ["Old Page", "Site"]
    # One that shows what the listing wants is never left out, even if there is no room.
    assert [one.title for one in fit(ordered, needs, skills, lambda _: 2).document.projects] == [
        "Budget Bot"
    ]


@pytest.mark.parametrize("seed", range(40))
def test_a_cv_for_a_listing_says_nothing_new(seed: int, document, student, make_job) -> None:
    """Whatever a listing asks for, the CV holds only what the student wrote."""
    chance = random.Random(seed)
    asked = chance.sample(sorted(CATALOGUE), 12)
    text = f"Must have: {', '.join(asked[:6])}. Nice to have: {', '.join(asked[6:])}."
    job = make_job(title=f"{asked[0]} Intern", description=text)
    cv = tailored(document, student, job, pages=lambda _: chance.choice([1, 2]))
    assert pieces(cv) <= pieces(document)
    assert Counter(cv.skills) == Counter(document.skills), "no skill is added or dropped"
    assert cv.experience == document.experience
    assert cv.contact == document.contact


def test_advice_says_what_the_cv_shows(document, student, make_job) -> None:
    job = make_job(description="You know Python, SQL and Docker. Rust is a plus.")
    skills = StudentSkills(student.skills)
    found = {one.options[0]: one for one in advise(document, job, skills.needs(job), skills)}
    assert found["Python"].kind == "shown"
    assert found["Python"].where == ("IT assistant", "Budget Bot")
    assert found["SQL"].kind == "listed", "a skill without a project that uses it"
    assert (found["Docker"].kind, found["Docker"].where) == ("not_listed", ("Budget Bot",))
    assert (found["Rust"].kind, found["Rust"].is_optional) == ("missing", True)


def test_advice_reads_the_whole_cv(document, student, make_job) -> None:
    changes = {"summary": "I like Rust.", "certificates": ["AWS Cloud Practitioner"]}
    skills = StudentSkills(student.skills)
    job = make_job(title="Intern", description="You know Rust, AWS and Kubernetes.")
    cv = document.model_copy(update=changes)
    found = {one.options[0]: one.kind for one in advise(cv, job, skills.needs(job), skills)}
    assert found == {"Rust": "only_named", "AWS": "only_named", "Kubernetes": "missing"}


def test_projects_with_the_same_name_both_stay(student) -> None:
    same = [{"name": "Tool", "description": "one"}, {"name": "tool", "description": "two"}]
    changed = Profile.model_validate(student.model_dump() | {"projects": same})
    assert [one.text for one in compose(changed, CvDetails()).projects] == ["One", "Two"]
    details = CvDetails.model_validate({"projects": [{"name": "TOOL", "when": "2026"}]})
    projects = compose(changed, details).projects
    assert [(one.text, one.when) for one in projects] == [("One", "2026"), ("Two", "")]


def test_advice_names_the_word_of_the_listing(student, make_job) -> None:
    changed = Profile.model_validate(student.model_dump() | {"skills": ["k8s", "PostgreSQL"]})
    job = make_job(title="Intern", description="You know Kubernetes and SQL.")
    skills = StudentSkills(changed.skills)
    document = compose(changed, CvDetails())
    found = {one.options[0]: one for one in advise(document, job, skills.needs(job), skills)}
    other = found["Kubernetes"]
    assert (other.kind, other.yours, other.listing_word) == ("other_word", "k8s", "Kubernetes")
    assert (found["SQL"].kind, found["SQL"].yours) == ("implied", "PostgreSQL")
    changed = Profile.model_validate(student.model_dump() | {"skills": ["FastAPI"]})
    skills = StudentSkills(changed.skills)
    job = make_job(title="Intern", description="You know Python.")
    (advice,) = advise(compose(changed, CvDetails()), job, skills.needs(job), skills)
    assert (advice.kind, advice.yours) == ("implied", "FastAPI"), "it does not say Python"


def test_two_jobs_with_the_same_title_are_both_seen(student, make_job) -> None:
    roles = [{"role": "Intern", "skills": ["Python"]}, {"role": "Intern", "skills": ["Rust"]}]
    document = compose(student, CvDetails.model_validate({"experience": roles}))
    job = make_job(title="Trainee", description="You know Python.")
    skills = StudentSkills(student.skills)
    (advice,) = advise(document, job, skills.needs(job), skills)
    assert advice.kind == "shown"


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("I know Python and SQL well.", []),
        ("I have used Kubernetes and Docker in production.", ["Docker", "Kubernetes"]),
        ("My game is written in JavaScript.", []),  # the description of a project says so
        ("I would like to join Rust Labs as a Rust Intern.", []),  # the listing's own words
        ("I would like to go further.", []),
    ],
)
def test_a_letter_that_claims_more_than_the_profile(text, names, student, make_job) -> None:
    job = make_job(title="Rust Intern", company="Rust Labs")
    assert not_in_profile(text, student, job) == names


@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_fixed_letter_claims_nothing_new(language, student, make_job) -> None:
    job = make_job(description="Kubernetes, Rust, Go and Python.")
    letter = RuleAssistant().write_letter(job, student, language)
    assert not_in_profile(f"{letter.subject}\n{letter.body}", student, job) == []
