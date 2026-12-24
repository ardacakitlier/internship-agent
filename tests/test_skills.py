"""Which technologies a listing asks for, and what the score by keywords makes of them."""

import random
import time

import pytest

from internship_agent.assistant import RuleAssistant
from internship_agent.skills import CATALOGUE, Need, StudentSkills, bases_of, keywords, wishes


@pytest.fixture
def asked(make_job):
    """asked('Python or Java') -> ['Python/Java']; what is nice to have ends with a '?'."""

    def read(description: str, *own: str, title: str = "Intern", company: str = "Acme"):
        job = make_job(title=title, company=company, description=description)
        needs = StudentSkills(own).needs(job)
        return ["/".join(need.options) + "?" * need.is_optional for need in needs]

    return read


# --- One name ---


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("You know Python well.", ["Python"]),
        ("python3 scripts", ["Python"]),
        ("Experience with Node.js, k8s and Postgres", ["Node.js", "Kubernetes", "PostgreSQL"]),
        ("React Native, not the web", ["React Native"]),
        ("ASP.NET and C#", [".NET", "C#"]),
        ("C++ on microcontrollers", ["C++"]),
        ("Podstawy uczenia maszynowego", ["Machine learning"]),
        ("CI/CD with GitHub Actions", ["CI/CD", "GitHub Actions"]),
        ("TCP/IP basics", ["TCP/IP"]),
        ("JavaScript only", ["JavaScript"]),
        ("Pythonic thinking, SQLite-like", ["SQLite"]),
    ],
)
def test_technologies_are_read_in_any_spelling(asked, text: str, names: list[str]) -> None:
    assert asked(text) == names


@pytest.mark.parametrize(
    "text",
    [
        "We react quickly. React to feedback.",
        "Go to our careers page. Let's go!",
        "R&D team, C-level support, vitamin C",
        "You excel in teamwork. Excel at what you do.",
        "Internship in Spring 2027. Spring/Summer program. Starting this Spring.",
        "Express your interest. A swift reply. Guard rails and tailwind.",
        "A rust-free car, a unity of teams, a scala of options",
        "See https://github.com/acme/python or www.docker.com, or write to java@acme.com.",
        "Visit python.org",
        "Work with rest and sap",
    ],
)
def test_normal_words_and_addresses_are_no_technologies(asked, text: str) -> None:
    assert asked(text) == []


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Python, Go or Rust", ["Python/Go/Rust"]),
        ("Services written in Go.", ["Go"]),
        ("Programowanie w C", ["C"]),
        ("Analysis in R (statistics)", ["R"]),
        ("React, Node and Jest", ["React", "Node.js", "Jest"]),
        ("Java, Spring", ["Java", "Spring Boot"]),
    ],
)
def test_short_names_count_next_to_others(asked, text: str, names: list[str]) -> None:
    assert asked(text) == names


def test_the_company_is_not_a_skill(asked) -> None:
    assert asked("At GitLab we use Ruby.", company="GitLab") == ["Ruby"]
    assert asked("At Acme we use GitLab.", company="Acme") == ["Git"]


def test_letters_that_only_look_the_same_do_no_harm(asked) -> None:
    """Regression: 'ı' and 'ſ' match i and s without regard to case, but are no key."""
    assert asked("LINUX, lınux, ſql, SQL, ＳＱＬ") == ["Linux", "SQL"]


# --- Lists ---


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Java and Kotlin", ["Java", "Kotlin"]),
        ("Java or Kotlin", ["Java/Kotlin"]),
        ("Java, Kotlin or Scala", ["Java/Kotlin/Scala"]),
        ("Python, C/C++, Git", ["Git", "Python", "C/C++"]),
        ("Python/SQL", ["Python", "SQL"]),
        ("Python and Java or Kotlin", ["Python", "Java/Kotlin"]),
        ("Java or Kotlin, SQL, Git", ["Java/Kotlin", "SQL", "Git"]),
        ("Python or Java, SQL or NoSQL", ["Python/Java", "SQL/NoSQL"]),
        ("One of: Python, Java, C#", ["Python/Java/C#"]),
        ("a language such as Python, Java", ["Python/Java"]),
        ("a cloud (e.g. AWS, Azure)", ["AWS/Azure"]),
        ("Python, Java or a similar language", ["Python/Java"]),
        ("Python lub Java", ["Python/Java"]),
        ("Python i Java", ["Python", "Java"]),
        ("jeden z języków: Python, Java", ["Python/Java"]),
        ("np. Python, Java", ["Python/Java"]),
    ],
)
def test_a_choice_is_one_need(asked, text: str, names: list[str]) -> None:
    assert sorted(asked(text)) == sorted(names)


def test_the_title_counts_and_repeats_do_not(asked) -> None:
    text = "Python every day. Python or Java. Docker is a plus. Later: Docker."
    assert asked(text, title="Python Intern") == ["Python", "Docker"]


# --- Nice to have ---


def test_nice_to_have_is_kept_apart(asked) -> None:
    text = "Requirements:\nPython\nNice to have:\nDocker\nAWS\nWhat we offer:\nGit training"
    assert asked(text) == ["Python", "Git", "Docker?", "AWS?"]
    assert asked("Python. Docker is a plus. SQL.") == ["Python", "SQL", "Docker?"]
    assert asked("Mile widziane:\nDocker\nWymagania\nSQL") == ["SQL", "Docker?"]


def test_a_short_heading_ends_the_nice_to_have_part() -> None:
    text = "Nice to have\nDocker\nRequirements\nSQL\nMust have: Git"
    parts = {sentence.words: sentence.is_optional for sentence in wishes(text)}
    assert parts["Docker"] and not parts["SQL"] and not parts["Must have: Git"]


@pytest.mark.parametrize(
    "line",
    ["Nice to have", "Mile widziane:", "Preferred qualifications", "What would be a plus",
     "Bonus points if you know", "Our nice-to-haves", "Dodatkowym atutem będzie:",
     "Dodatkowym atutem będzie"],
)  # fmt: skip
def test_a_heading_is_about_the_lines_below(asked, line: str) -> None:
    assert asked(f"SQL\n{line}\nDocker\nAWS") == ["SQL", "Docker?", "AWS?"]


@pytest.mark.parametrize(
    "line",
    ["Docker is a plus", "Docker (nice to have)", "Docker preferred", "Bonus: Docker",
     "Experience with Docker is a plus"],
)  # fmt: skip
def test_a_remark_about_one_thing_says_nothing_about_the_next(asked, line: str) -> None:
    """Regression: one short 'Docker is a plus' made everything after it optional."""
    assert asked(f"{line}\nSQL") == ["SQL", "Docker?"]
    assert asked(f"{line}. SQL is needed.") == ["SQL", "Docker?"]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Python is required, Docker is a plus", ["Python", "Docker?"]),
        ("Python and SQL required, Docker, AWS a plus", ["Python", "SQL", "Docker?", "AWS?"]),
        ("Docker is a plus, but Python is required", ["Python", "Docker?"]),
        ("Python required, nice to have: Docker, AWS", ["Python", "Docker?", "AWS?"]),
        ("Docker is a plus, not required", ["Docker?"]),
        ("Docker, AWS, Git are a plus", ["Docker?", "AWS?", "Git?"]),
    ],
)
def test_one_sentence_can_say_both(asked, text: str, names: list[str]) -> None:
    assert asked(text) == names


def test_abbreviations_do_not_end_a_sentence() -> None:
    text = (
        "A plus: databases, e.g. Redis. Work min. 20 h. Znasz np. Python. Od 3. roku. W j. polskim"
    )
    assert [sentence.words for sentence in wishes(text)] == [
        "A plus: databases, e.g. Redis", "Work min. 20 h", "Znasz np. Python", "Od 3. roku",
        "W j. polskim",
    ]  # fmt: skip


# --- What the student has ---


def test_a_framework_covers_its_language_but_not_the_other_way_round() -> None:
    student = StudentSkills(["FastAPI", "Java"])
    assert student.covering("Python") == "FastAPI"
    assert student.covering("Spring Boot") is None
    assert StudentSkills(["Python", "FastAPI"]).covering("Python") == "Python", "the skill itself"
    assert list(bases_of("Next.js")) == ["React", "JavaScript"]


@pytest.mark.parametrize("written", ["react", "ReactJS", "HTML/CSS & React", " React "])
def test_the_profile_may_write_a_skill_as_it_likes(written: str) -> None:
    assert StudentSkills([written]).covering("React") == written.strip()


def test_a_skill_that_is_not_in_the_catalogue_is_found_too(asked, make_job) -> None:
    assert asked("Fusion 360 and CAD. A cadre of experts.", "fusion 360", "CAD") == [
        "fusion 360", "CAD",
    ]  # fmt: skip
    need = StudentSkills(["Fusion 360", " ", ""]).needs(make_job(description="fusion 360"))
    assert need == [Need(("Python",)), Need(("Fusion 360",), yours="Fusion 360")]


def test_either_option_is_enough(make_job) -> None:
    job = make_job(title="Intern", description="Java or Kotlin")
    assert StudentSkills(["kotlin"]).needs(job)[0].yours == "kotlin"


def test_skills_nobody_asks_for() -> None:
    student = StudentSkills(["Python", "python3", "FastAPI", "Fusion 360"])
    assert student.not_among({"Python"}) == ["FastAPI", "Fusion 360"], "both spell Python"


def test_the_catalogue_only_builds_on_itself() -> None:
    assert {base for skill in CATALOGUE.values() for base in skill.builds_on} <= set(CATALOGUE)
    assert all(name not in bases_of(name) for name in CATALOGUE)


# --- The score by keywords ---


@pytest.fixture
def score(make_job, profile):
    """score('Python and React', Python='beginner') of a student who knows only that."""

    def run(description: str, interests: tuple[str, ...] = (), /, **known: str | None) -> int:
        levels = {name: level for name, level in known.items() if level}
        student = profile.model_copy(
            update={"skills": [*known], "skill_levels": levels, "interests": [*interests]}
        )
        return keywords(make_job(title="Intern", description=description), student).score

    return run


def test_the_score_counts_skills_and_interests(make_job, profile) -> None:
    job = make_job(description="Python and SQL for the backend. Docker or Podman, React")
    found = keywords(job, profile)
    assert (found.skills, found.interests) == (["Python", "SQL"], ["backend"])
    counted = [("/".join(need.options), worth, most) for need, worth, most in found.counted]
    assert counted == [("Python", 8, 10), ("SQL", 8, 10), ("Docker", 0, 10), ("React", 0, 10)]
    assert (found.worth, found.asked, found.for_skills, found.for_interests) == (16, 40, 22, 5)
    assert found.score == 30 + 22 + 5


def test_the_score_counts_only_what_the_page_shows(make_job, profile) -> None:
    """Regression: 'Python. Python or Java' gave points for Java, which the page does not list."""
    java = profile.model_copy(update={"skills": ["Java"], "interests": []})
    found = keywords(make_job(title="Intern", description="Python. Python or Java."), java)
    assert (found.skills, found.score) == ([], 30)
    assert [one.need.options for one in found.counted] == [("Python",)]


def test_missing_skills_lower_the_score(score) -> None:
    """Regression: a listing that also wanted LLMs, React and HTML/CSS had 95 points, because only
    the skills that the student has were counted."""
    known = {"Python": "advanced", "SQL": "advanced", "Git": "advanced", "JavaScript": "advanced"}
    interests = ("backend", "data", "testing")
    has_all = "Python, SQL, Git and JavaScript. You like backend, data and testing. "
    assert score(has_all, interests, **known) == 100
    assert score(has_all + "React and HTML/CSS.", interests, **known) == 82
    assert score(has_all + "React, HTML/CSS, AWS and Kubernetes.", interests, **known) < 80


def test_a_required_skill_weighs_more_than_one_that_is_nice_to_have(score) -> None:
    known = {"Python": "advanced", "SQL": "advanced"}
    complete, wish, demand = (
        score(text, **known)
        for text in ("Python and SQL.", "Python and SQL. Docker is a plus.", "Python, SQL, Docker.")
    )
    assert complete > wish > demand


def test_the_level_of_a_skill_counts(score) -> None:
    text = "Python and SQL. Git is a plus."
    levels = ("beginner", "intermediate", "advanced")
    worst, middle, best = (score(text, Python=one, SQL=one, Git=one) for one in levels)
    assert worst < middle < best
    assert score(text) < worst, "a little is more than nothing"
    assert score(text, Python="advanced", SQL="beginner") > score(text, Python="beginner", SQL=None)


def test_a_skill_without_a_level_counts_as_intermediate(score, make_job, profile) -> None:
    assert score("Python and SQL.", Python=None) == score("Python and SQL.", Python="intermediate")
    [python] = keywords(make_job(title="Intern", description="Python"), profile).counted
    assert (python.need.yours, python.need.level) == ("Python", None), "the page can say so"


def test_the_best_known_option_counts(make_job) -> None:
    levels = {"Java": "beginner", "Python": "advanced", "FastAPI": "beginner"}
    student = StudentSkills(["Java", "FastAPI", "Python"], levels)
    [either] = student.needs(make_job(title="Intern", description="Java or Python"))
    assert (either.yours, either.level) == ("Python", "advanced")
    [framework] = student.needs(make_job(title="Intern", description="FastAPI"))
    assert (framework.yours, framework.level) == ("FastAPI", "beginner")
    [react] = student.needs(make_job(title="Intern", description="React"))
    assert (react.yours, react.level) == (None, None)


def test_the_scale_of_the_score(score) -> None:
    """As for the AI: 80 has most of what is asked for, 60 is a stretch, 40 is too little."""
    asks, interests = (
        "Python, SQL, Git, React. Backend, data, testing.",
        ("backend", "data", "testing"),
    )
    names = ("Python", "SQL", "Git", "React")

    def of(level: str, count: int) -> int:
        return score(asks, interests, **dict.fromkeys(names[:count], level))

    assert (of("advanced", 4), of("intermediate", 4), of("beginner", 4)) == (100, 89, 78)
    assert (of("beginner", 2), of("beginner", 0)) == (62, 45)
    assert score(asks) == score("You are curious.", Python="advanced") == 30


def test_a_listing_that_names_one_skill_is_no_perfect_match(score) -> None:
    assert score("Excel", Excel="advanced") == score("Excel and SAP", Excel="advanced") == 58


def test_the_rules_say_what_is_missing(make_job, profile) -> None:
    job = make_job(description="Python or Java. React. Docker is a plus.")
    facts = RuleAssistant().assess(job, profile)
    assert facts.reasons_against == ["Not in your profile: React"], "Python is one of the options"
    job = make_job(description="Java or Kotlin. React and Git and AWS and Linux.")
    [reason] = RuleAssistant().assess(job, profile).reasons_against
    assert reason == "Not in your profile: React, Git, AWS, Linux", "four are enough"
    turkish = profile.model_copy(update={"message_language": "tr"})
    assert RuleAssistant().assess(make_job(description="React"), turkish).reasons_against == [
        "Profilinde yok: React"
    ]


# --- Speed ---


@pytest.mark.parametrize(
    "text",
    ["Python, " * 25_000, "C/" * 100_000, "a" * 200_000, "one of " * 28_000, "github." * 28_000,
     "e. g. " * 33_000, "Spring" + " " * 200_000 + "2027", "required, a plus, " * 11_000],
    ids=["list", "slashes", "letters", "examples", "addresses", "dots", "spaces", "clauses"],
)  # fmt: skip
def test_strange_texts_take_no_time(asked, text: str) -> None:
    check_speed(asked, text)


def test_thousands_of_different_choices_take_no_time(asked) -> None:
    pick = random.Random(1)
    choices = (" or ".join(pick.sample(sorted(CATALOGUE), 3)) for _ in range(8000))
    check_speed(asked, ". ".join(choices))


def check_speed(asked, text: str) -> None:
    start = time.perf_counter()
    asked(text)
    assert time.perf_counter() - start < 3
