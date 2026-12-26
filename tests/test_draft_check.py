"""Listing, company, position, letter and CV have to belong together."""

from datetime import UTC, datetime

import pytest

from internship_agent.cv import CvDetails
from internship_agent.cv_files import plan_cv
from internship_agent.draft_check import Checked, check_draft
from internship_agent.models import Letter

JOBS = "jobs@acme.example"
GOOD_ONE = Checked()  # nothing speaks against a draft
GOOD = Letter(subject="Application: Python Intern", body="I would like to work at Acme.")


@pytest.fixture
def world(store, profile, cvs, make_job):
    class World:
        def add(self, **changes) -> int:
            values = {"source": "greenhouse", "description": f"Send your CV to {JOBS}"} | changes
            values.setdefault("url", f"https://example.com/{values.get('title')}")
            before = {job.id for job in store.jobs("new")}
            assert store.add_job(make_job(**values))
            (new,) = {job.id for job in store.jobs("new")} - before
            return new

        def check(self, job_id: int = 1, letter: Letter = GOOD, cv=None) -> Checked:
            return check_draft(
                store.job(job_id),
                store.listing_state(job_id),
                letter,
                cv or cvs.chosen_for(job_id),
                profile,
                store.other_jobs(job_id),
            )

        def cv_for(self, job_id: int):
            stored = store.job(job_id)
            plan = plan_cv(profile, CvDetails(), stored.job)
            return cvs.build(plan, stored, datetime(2027, 1, 4, tzinfo=UTC))

    one = World()
    one.add(title="Python Intern")
    return one


def write(subject: str = "", body: str = "") -> Letter:
    return Letter(subject=subject, body=body)


def test_what_belongs_together_can_become_a_draft(world) -> None:
    assert world.check() == GOOD_ONE
    assert world.check(letter=write("Application", "About the PYTHON intern position")) == GOOD_ONE
    assert world.check(letter=write("Hello Acme", "I like it.")) == GOOD_ONE


def test_a_letter_for_another_company_is_stopped(world) -> None:
    world.add(title="Data Intern", company="Globex", description="Apply on our site")
    letter = write("Python Intern", "I have always wanted to work at Globex.")
    assert world.check(letter=letter) == Checked(mismatch="other_company", name="Globex")
    assert world.check(letter=write("Python Intern", "a globexlike place")) == GOOD_ONE


def test_a_company_that_is_also_a_skill_is_no_other_company(world, profile) -> None:
    world.add(title="Data Intern", company="Snowflake")
    letter = write("Python Intern", "I use Snowflake at university.")
    assert world.check(letter=letter).mismatch == "other_company"
    profile.skills.append("Snowflake")
    assert world.check(letter=letter) == GOOD_ONE


def test_a_letter_for_another_position_is_stopped(world) -> None:
    world.add(title="Data Intern")
    letter = write("Data Intern", "I would like to work at Acme.")
    assert world.check(letter=letter) == Checked(mismatch="other_position", name="Data Intern")
    both = write("Python Intern", "You also look for a Data Intern, and I would like either.")
    assert world.check(letter=both) == GOOD_ONE


def test_a_letter_that_could_be_for_anybody_is_stopped(world) -> None:
    assert (
        world.check(letter=write("Application", "I am a student.")).mismatch == "unrelated_letter"
    )
    assert world.check(letter=write()).mismatch == "unrelated_letter"


def test_a_cv_for_another_listing_is_stopped(world, cvs) -> None:
    other = world.add(title="Data Intern")
    world.cv_for(other)
    cv = cvs.chosen_for(other)
    assert cv.is_for_listing
    assert world.check(cv=cv) == Checked(mismatch="other_cv")
    assert world.check(other, write("Data Intern", "Acme"), cv) == GOOD_ONE


def test_the_cv_for_this_listing_and_the_general_one_are_right(world, cvs) -> None:
    assert world.check(cv=cvs.chosen_for(1)) == GOOD_ONE
    world.cv_for(1)
    cv = cvs.chosen_for(1)
    assert cv.is_for_listing and world.check(cv=cv) == GOOD_ONE


@pytest.mark.parametrize(
    ("change", "mismatch"),
    [
        ("UPDATE jobs SET closed_at = '2026-12-20T10:00:00+00:00'", "closed"),
        ("UPDATE jobs SET closes_on = '2020-01-01'", "expired"),
        ("UPDATE jobs SET seen_at = '2020-01-01 10:00:00'", "unseen"),
        ("UPDATE jobs SET job = json_set(job, '$.description', 'Apply on our site')", "portal"),
        ("UPDATE jobs SET text_gone_at = '2026-12-20T10:00:00+00:00'", "text_gone"),
        # Closed counts more than how to apply: then nothing is prepared at all.
        (
            "UPDATE jobs SET closes_on = '2020-01-01', text_gone_at = '2026-12-20T10:00:00+00:00'",
            "expired",
        ),
    ],
)
def test_an_old_listing_or_one_with_its_own_form_gets_no_draft(
    world, store, change, mismatch
) -> None:
    with store._db as db:
        db.execute(change)
    assert world.check() == Checked(mismatch=mismatch)


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE jobs SET job = json_set(job, '$.description', 'Python and SQL')",
        "UPDATE jobs SET job = json_set(job, '$.description', '')",
        "UPDATE jobs SET job = json_set(job, '$.source', 'adzuna')",
    ],
)
def test_a_listing_without_an_address_is_no_reason_against_a_draft(world, store, change) -> None:
    with store._db as db:
        db.execute(change)
    assert world.check() == GOOD_ONE


def test_a_page_that_has_no_text_any_more_says_nothing(world, store) -> None:
    job = store.job(1).job
    assert job.source == "greenhouse" and job.description
    store.add_job(job.model_copy(update={"description": ""}))
    assert world.check() == Checked(mismatch="text_gone")
    store.add_job(job)
    assert world.check() == GOOD_ONE


def test_a_listing_that_closes_later_is_open(world, store) -> None:
    with store._db as db:
        db.execute("UPDATE jobs SET closes_on = '2999-01-01'")
    assert world.check() == GOOD_ONE
