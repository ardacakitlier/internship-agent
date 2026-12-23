"""The rules that protect against sending, checked in the database itself."""

import pytest

from internship_agent.models import Letter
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
