"""The rules that protect against sending, checked in the database itself."""

import pytest

from internship_agent.models import Decision, Letter
from internship_agent.store import Store

LETTER = Letter(subject="S", body="B")


@pytest.fixture
def open_draft(store, make_job) -> Store:
    """Job 1 is offered, and message 7 shows a preview of the email 'hash'."""
    store.add_job(make_job())
    store.set_status(1, "offered")
    assert store.save_draft(1, "jobs@example.com", LETTER, "hash")
    store.link_draft_message(1, 7)
    return store


def test_an_email_is_claimed_once(open_draft: Store) -> None:
    assert open_draft.claim_draft(1, 7, "hash") == "claimed"
    assert open_draft.claim_draft(1, 7, "hash") == "unclear"
    open_draft.mark_applied(1, "sent")
    assert open_draft.claim_draft(1, 7, "hash") == "closed"
    assert open_draft.job(1).status == "applied"


@pytest.mark.parametrize(
    ("message_id", "content", "expected"),
    [(7, "other", "changed"), (6, "hash", "closed"), (6, "other", "closed")],
)
def test_the_wrong_preview_is_not_claimed(open_draft, message_id, content, expected) -> None:
    assert open_draft.claim_draft(1, message_id, content) == expected
    assert open_draft.draft(1).status == "draft"


@pytest.mark.parametrize("status", ["new", "rejected", "skipped", "applied"])
def test_only_an_offered_job_is_claimed(open_draft, status) -> None:
    open_draft.set_status(1, status)
    assert open_draft.claim_draft(1, 7, "hash") == "closed"
    assert not open_draft.save_draft(1, "jobs@example.com", LETTER, "hash")
    assert open_draft.draft(1).status == "draft"


def test_skipping_closes_job_and_draft_together(open_draft: Store) -> None:
    assert open_draft.skip_job(1)
    assert (open_draft.job(1).status, open_draft.draft(1).status) == ("skipped", "cancelled")
    assert not open_draft.skip_job(1)


@pytest.mark.parametrize("status", ["sending", "sent"])
def test_a_draft_that_may_be_out_is_never_replaced(open_draft, status) -> None:
    open_draft.set_draft_status(1, status)
    assert not open_draft.save_draft(1, "jobs@example.com", LETTER, "new hash")
    assert not open_draft.cancel_draft(1, 7)
    open_draft.skip_job(1)
    assert open_draft.draft(1).status == status


def test_two_programs_cannot_both_claim(tmp_path, make_job) -> None:
    """For example when `start` runs in two windows."""
    first, second = Store(tmp_path / "agent.db"), Store(tmp_path / "agent.db")
    first.add_job(make_job())
    first.set_status(1, "offered")
    first.save_draft(1, "jobs@example.com", LETTER, "hash")
    first.link_draft_message(1, 7)
    assert [store.claim_draft(1, 7, "hash") for store in (first, second)] == ["claimed", "unclear"]
    first.close()
    second.close()


def first_party(make_job, **changes):
    return make_job(source="greenhouse", provider_id="greenhouse:1", **changes)


@pytest.mark.parametrize("status", ["new", "rejected"])
def test_an_edited_listing_is_judged_again(store, make_job, make_assessment, status) -> None:
    store.add_job(first_party(make_job))
    store.save_evaluation(1, make_assessment(), Decision(keep=False, score=10))
    store.set_status(1, status, "too many hours")
    assert not store.add_job(first_party(make_job)), "the same text changes nothing"
    assert store.job(1).assessment
    assert not store.add_job(first_party(make_job, description="Now only 12 hours per week"))
    stored = store.job(1)
    assert (stored.status, stored.assessment, stored.decision) == ("new", None, None)
    assert stored.job.description == "Now only 12 hours per week"


@pytest.mark.parametrize("status", ["offered", "skipped", "applied"])
def test_a_listing_the_student_saw_is_left_alone(store, make_job, status) -> None:
    store.add_job(first_party(make_job))
    store.set_status(1, status)
    store.add_job(first_party(make_job, description="Edited"))
    stored = store.job(1)
    assert stored.status == status
    assert stored.job.description != "Edited"


def test_shortened_copies_do_not_count_as_edits(store, make_job, make_assessment) -> None:
    """Otherwise every search would ask the AI about the same opening again."""
    store.add_job(first_party(make_job))
    copy = make_job(source="adzuna", provider_id="adzuna:7", description="Python and…")
    store.add_job(copy)
    store.save_evaluation(1, make_assessment(), Decision(keep=False, score=10))
    store.set_status(1, "rejected")
    store.add_job(copy.model_copy(update={"description": "…SQL"}))
    store.add_job(first_party(make_job, description=""))
    assert store.job(1).status == "rejected"


def test_listings_that_disappeared_are_not_read_anymore(store, make_job) -> None:
    jobs = [make_job(title=f"{n} Intern", url=f"https://x.example/{n}") for n in (1, 2)]
    store.add_jobs(jobs)
    with store._db:
        store._db.execute("UPDATE jobs SET seen_at = datetime('now', '-31 days')")
    store.add_jobs(jobs[:1])
    assert [stored.job.title for stored in store.open_jobs()] == ["1 Intern"]
    store.add_jobs(jobs[1:])
    assert len(store.open_jobs()) == 2, "back when it is listed again"
