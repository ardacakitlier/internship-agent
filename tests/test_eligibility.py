"""Whether the student may apply, which is another question than how well the skills fit.

The listings are made up. They repeat the shape of real ones that were judged wrongly: a big
technology company, a car supplier and a software company.
"""

import pytest

from internship_agent.assistant import RuleAssistant
from internship_agent.bot import Bot
from internship_agent.eligibility import Trip, check, eligibility
from internship_agent.models import Assessment
from internship_agent.pipeline import search
from internship_agent.profile import Education
from internship_agent.scoring import decide
from internship_agent.store import StoredJob
from internship_agent.texts import Texts
from test_pipeline import NoCommute, Reader, Source

SKILLS = "You know Python and SQL. You like backend work.\n"
FOUR_MONTHS = SKILLS + (
    "Paid, full-time internship in our Warsaw team\n"
    "Must be actively enrolled in a university program during the internship\n"
    "Duration: Minimum 4 months (recommended 6 months)\n"
    "Post-internship career opportunities (full-time or part-time)"
)
SUMMER = SKILLS + (
    "Currently pursuing a Bachelor's degree\n"
    "Required to work from the office full time\n"
    "Duration: 3-6 months (summer internship)\n"
    "Ability to communicate effectively in English"
)
GRADUATION = SKILLS + (
    "Join our Summer 2027 internship, a 12-week program\n"
    "Your graduation date is between December 2027 and July 2028\n"
    "We prepare you for a full-time engineering career"
)
THIRTY_HOURS = SKILLS + (
    "Are currently pursuing a degree in Computer Science\n"
    "Are comfortable communicating in English and Polish (minimum B2 level)\n"
    "Are available to work 30-35 hours per week\n"
    "Contract for a minimum of 6 months\n"
    "Flexible scheduling, so that you can combine it with your studies"
)
THIRTY_HOURS_IN_POLISH = SKILLS + (
    "Status studentki/studenta kierunków informatycznych\n"
    "Swobodnie komunikujesz się w języku angielskim (język niemiecki będzie dodatkowym plusem)\n"
    "Dostępność: minimum 30 godzin tygodniowo\n"
    "Umowa zlecenie (min. 6 miesięcy)\n"
    "Elastyczne godziny stażu"
)


@pytest.fixture
def student(profile):
    """In the 2nd year, until 2029, with English and without Polish. 28 free hours a week."""
    studies = Education(university="Example University", degree="CS", year=2, graduation="2029")
    return profile.model_copy(update={"education": studies, "languages": {"en": "B2"}})


@pytest.fixture
def judge(make_job, student):
    """As in the free mode: the rules read the listing, and Python decides."""

    def run(text: str, profile=student, **changes):
        job = make_job(description=text, **changes)
        facts = RuleAssistant().assess(job, profile)
        return decide(job, facts, profile, NoCommute(), lambda _: None, by_rules=True)

    return run


@pytest.fixture
def states(make_job, student):
    def run(text: str, profile=student, **facts) -> dict[str, str]:
        job = make_job(description=text)
        read = RuleAssistant().assess(job, profile).model_copy(update=facts)
        return {one.kind: one.state for one in check(job, read, profile, Trip(), by_rules=True)}

    return run


# --- The listings that were judged wrongly ---


def test_a_perfect_skill_match_with_an_unmet_requirement_is_not_offered(judge) -> None:
    """Regression: 30 hours and Polish B2 were demanded, and it was a 'strong match' of 95."""
    decision = judge(THIRTY_HOURS)
    assert decision.score >= 60, "the score still says how well the skills fit"
    assert (decision.eligibility, decision.keep, decision.has_conflict) == (
        "not_eligible", False, True,
    )  # fmt: skip
    assert "Needs Polish B2, which is not in your profile" in decision.cons
    assert any("30 h a week" in con for con in decision.cons)


def test_flexible_hours_are_not_fewer_hours(judge, states) -> None:
    decision = judge(THIRTY_HOURS_IN_POLISH)
    assert decision.eligibility == "not_eligible"
    assert decision.cons[0].startswith("Needs 30 h a week")
    assert states(THIRTY_HOURS_IN_POLISH)["flexible"] == "info"
    assert not any("German" in con for con in decision.cons), "a wish is no obstacle"


def test_full_time_for_four_months_is_a_question_and_no_refusal(judge) -> None:
    """Regression: 'full-time' was not read at all, and nothing said that it needs a question."""
    decision = judge(FOUR_MONTHS)
    assert (decision.eligibility, decision.keep) == ("conditional", True)
    assert any("~40 h a week" in con and "Ask about the dates" in con for con in decision.cons)


def test_full_time_in_the_summer_fits(states, judge) -> None:
    decision = judge(SUMMER)
    assert (decision.keep, states(SUMMER)["time"]) == (True, "met")
    assert decision.eligibility == "eligible"


def test_another_year_of_graduation_rules_it_out(judge, student) -> None:
    """Regression: a listing for students who graduate in 2028 was offered to one of 2029."""
    decision = judge(GRADUATION)
    assert (decision.eligibility, decision.keep) == ("not_eligible", False)
    assert "Wants graduation between December 2027 and July 2028, yours is 2029" in decision.cons
    studies = student.education.model_copy(update={"graduation": "June 2028"})
    in_time = student.model_copy(update={"education": studies})
    assert judge(GRADUATION, in_time).eligibility == "eligible"


# --- Skills ---

DEMANDING = (
    "Requirements: Python, Kafka, Spark, Kubernetes, Terraform, React and AWS\n"
    "During the summer holidays, for three months"
)


def test_missing_skills_never_stop_an_application(judge) -> None:
    """They can be learned in an internship. They lower the score, and that is all."""
    decision = judge(DEMANDING)
    assert decision.score < 60 and not decision.keep, "not recommended"
    assert (decision.eligibility, decision.has_conflict) == ("eligible", False)
    assert any(con.startswith("Not in your profile: Apache Kafka") for con in decision.cons)


def test_skills_and_eligibility_do_not_change_each_other(judge) -> None:
    demand = "\nFluent Polish is required"
    for text in (SUMMER, DEMANDING):
        free, closed = judge(text), judge(text + demand)
        assert closed.score == free.score, "a language is no part of the technical match"
        assert (free.eligibility, closed.eligibility) == ("eligible", "not_eligible")


@pytest.mark.parametrize("by_rules", [True, False])
def test_a_low_score_never_closes_a_listing(make_job, make_assessment, student, store, by_rules):
    """Regression: with AI, a listing below the minimum was dropped for good."""

    class Low(Reader):
        def assess(self, job, profile):
            return make_assessment(skill_match=35)

    job = make_job(description=DEMANDING)
    reader = RuleAssistant() if by_rules else Low(make_assessment)
    found = search([Source(job)], store, student, reader, NoCommute(), lambda _: None, not by_rules)
    assert found.offers == []
    [waiting] = store.jobs("new")
    assert not waiting.decision.keep and store.jobs("rejected") == []


# --- Time ---


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("20 hours per week", "met"),
        ("30 hours per week", "unmet"),
        ("40 hours per week", "unclear"),  # perhaps in the summer
        ("Full-time internship", "unclear"),
        ("Full-time internship during the academic year", "unmet"),
        ("Full-time internship for at least 6 months", "unmet"),
        ("Full-time internship from July to September", "met"),
        ("Part-time internship", "met"),
        ("Full-time or part-time internship", "met"),
        ("1/2 etatu", "met"),
        ("3/4 etatu", "unmet"),
        ("Nothing about time", "not_stated"),
    ],
)
def test_time(states, text: str, state: str) -> None:
    assert states(text)["time"] == state


def test_part_time_is_a_question_for_a_student_with_little_time(states, student) -> None:
    busy = student.model_copy(update={"weekly_busy": {
        day: student.weekly_busy["tue"] for day in ("mon", "tue", "wed", "thu")
    }})  # fmt: skip
    assert states("Part-time internship", busy)["time"] == "unclear"


def test_hours_that_nobody_stated_are_not_held_against_a_listing(judge) -> None:
    decision = judge(SKILLS)
    assert (decision.eligibility, decision.keep) == ("unknown", True)
    assert decision.cons == ["Weekly hours not stated. You have 28 h free"]


# --- Studies ---


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("Studenci od 2 roku studiów", "met"),
        ("3rd year students or above", "unmet"),
        ("Students in their 1st year", "unmet"),
        ("Completed at least 2 years of university studies", "unclear"),
        ("Completed at least 3 years of university studies", "unmet"),
        ("Final-year students", "unmet"),
        ("Students in their penultimate year", "unclear"),
    ],
)
def test_year(states, text: str, state: str) -> None:
    assert states(text)["year"] == state


@pytest.mark.parametrize(
    ("yours", "text", "state"),
    [
        ("2029", "Graduating in 2029 or later", "met"),
        ("2029", "Graduating by the end of 2028", "unmet"),
        ("2029", "Expected graduation: June 2029", "unclear"),  # the profile gives no month
        ("Haziran 2029", "Expected graduation: June 2029", "met"),
        ("2029-02", "Expected graduation: June 2029", "unmet"),
        ("", "Graduating by the end of 2028", "unclear"),
        ("soon", "Graduating by the end of 2028", "unclear"),
    ],
)
def test_graduation(states, student, yours: str, text: str, state: str) -> None:
    studies = student.education.model_copy(update={"graduation": yours})
    assert states(text, student.model_copy(update={"education": studies}))["graduation"] == state


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("For students of computer science", "met"),
        ("For students and recent graduates", "met"),
        ("Recent graduates only", "unmet"),
        ("Bachelor's degree in Computer Science", "unclear"),
    ],
)
def test_status(states, text: str, state: str) -> None:
    assert states(text)["status"] == state


# --- Languages ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("English B2", "met"),
        ("English C1", "unmet"),
        ("Communicative English", "met"),
        ("Knowledge of English", "met"),
        ("Knowledge of Polish", "unmet"),
        ("Fluent Polish", "unmet"),
    ],
)
def test_required_language(states, judge, text: str, expected: str) -> None:
    assert states(text)["language"] == expected
    assert (judge(SKILLS + text).eligibility == "not_eligible") is (expected == "unmet")


@pytest.mark.parametrize(("yours", "state"), [("B1", "unclear"), ("B2", "met"), ("C1", "met")])
def test_a_language_without_a_level(states, student, yours: str, state: str) -> None:
    speaker = student.model_copy(update={"languages": {"en": yours}})
    assert states("Knowledge of English is required", speaker)["language"] == state


def test_a_language_that_is_only_a_wish_never_counts_against_it(judge, make_job, student) -> None:
    text = (
        SKILLS
        + "20 hours per week\nPolish B2 preferred\nIdeally in the final year. German is a plus"
    )
    assert judge(text).eligibility == "eligible"
    job = make_job(description=text)
    checks = check(job, RuleAssistant().assess(job, student), student, Trip(), by_rules=True)
    wishes = [(one.state, one.say(Texts("en"))) for one in checks if one.is_optional]
    assert ("unmet", "Polish B2 would be a plus, but is not in your profile") in wishes
    assert eligibility(checks) == "eligible"


# --- With the AI ---


def test_what_the_ai_read_counts_more_than_the_rules(make_job, make_assessment, student) -> None:
    job = make_job(description="Fluent Polish. 30 hours per week")
    facts = make_assessment(weekly_hours=20)  # and no required language
    decision = decide(job, facts, student, NoCommute(), lambda _: None)
    assert (decision.eligibility, decision.keep) == ("eligible", True)


def test_rules_alone_do_not_drop_what_the_ai_has_read(
    store, make_job, make_assessment, student
) -> None:
    """The AI is not asked about graduation. A rule that misreads it must not bury a listing."""
    by_rule, by_ai = make_job(title="A Intern"), make_job(title="B Intern")
    by_rule.description = SKILLS + "Graduating by the end of 2028"
    german = [{"code": "de", "level": "C1"}]
    reader = Reader(
        lambda job: make_assessment(required_languages=[] if job.title[0] == "A" else german)
    )
    result = search(
        [Source(by_rule, by_ai)], store, student, reader, NoCommute(), lambda _: None, True
    )
    assert result.offers == []
    (undecided,), (dropped,) = store.jobs("new"), store.jobs("rejected")
    assert (undecided.job.title, dropped.job.title) == ("A Intern", "B Intern")
    assert undecided.decision.is_doubtful and undecided.decision.eligibility == "not_eligible"


# --- What the student sees ---


def test_every_text_exists_in_both_languages(make_job, student) -> None:
    """A missing key or value would only fail when such a listing comes."""
    lines = [
        THIRTY_HOURS, FOUR_MONTHS, SUMMER, GRADUATION, SKILLS, "Part-time", "Summer internship",
        "During the academic year", "At least 2 months of the internship", "English and Polish B2",
        "Recent graduates only", "Bachelor's degree", "For students and graduates",
        "Studenci 2 roku", "Studenci 2-3 roku", "Studenci od 2 roku", "Po 2 roku studiów",
        "Final-year students", "Penultimate year students", "Graduating in 2028",
        "Graduating in 2028 or later", "Graduating by 2028", "Knowledge of German",
        "German is a plus", "English is a plus",
    ]  # fmt: skip
    undated = student.model_copy(
        update={"education": student.education.model_copy(update={"graduation": ""})}
    )
    trips = [Trip(), Trip(20), Trip(20, is_exact=True), Trip(is_remote=True)]
    for text in lines:
        job = make_job(description=text)
        for one in (student, undated):
            facts = RuleAssistant().assess(job, one)
            for trip in trips:
                for found in check(job, facts, one, trip, by_rules=True):
                    turkish, english = found.say(Texts("tr")), found.say(Texts("en"))
                    assert turkish and english
                    assert turkish != english, found
                    assert "None" not in turkish + english, found


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (SKILLS + "20 hours per week", "✅ You can apply"),
        (FOUR_MONTHS, "❔ Depends on something that is still open"),
        (SKILLS, "❔ Not enough information"),
        (THIRTY_HOURS, "⛔ You do not meet the requirements"),
    ],
)
def test_the_card_says_whether_one_may_apply(make_job, student, judge, text, line) -> None:
    job = make_job(description=text)
    decision = judge(text)
    bot = Bot.__new__(Bot)
    bot._text = Texts("en")
    card = bot.card(StoredJob(1, job, "new", None, decision))
    assert line in card
    assert card.index("Technical match") < card.index(line)


def test_an_assessment_has_the_same_fields_as_before() -> None:
    """They are part of the question to the AI. A new one would make every stored answer useless."""
    assert list(Assessment.model_fields) == [
        "is_internship", "skill_match", "listing_language", "required_languages", "weekly_hours",
        "runs_during_term", "office_address", "reasons_for", "reasons_against",
    ]  # fmt: skip
