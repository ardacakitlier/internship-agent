"""The rules that protect against a second draft, checked in the database itself."""

import pytest

from internship_agent.models import Decision, Letter
from internship_agent.store import Store

LETTER = Letter(subject="S", body="B")


@pytest.fixture
def open_draft(store, make_job) -> Store:
    """Job 1 is offered, and message 7 shows a preview of the email 'hash'."""
    store.add_job(make_job())
    store.set_status(1, "offered")
    assert store.save_draft(1, LETTER, "hash")
    store.link_draft_message(1, 7)
    return store


def test_a_draft_is_claimed_once(open_draft: Store) -> None:
    assert open_draft.claim_draft(1, 7, "hash") == "claimed"
    assert open_draft.claim_draft(1, 7, "hash") == "unclear"
    open_draft.mark_created(1, "r-1", "m1")
    assert open_draft.claim_draft(1, 7, "hash") == "closed"
    assert open_draft.job(1).status == "offered", "a draft is no application"
    open_draft.mark_applied(1, "manual")
    assert open_draft.claim_draft(1, 7, "hash") == "closed"
    assert (open_draft.job(1).status, open_draft.draft(1).status) == ("applied", "manual")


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
    assert not open_draft.save_draft(1, LETTER, "hash")
    assert open_draft.draft(1).status == "draft"


def test_skipping_closes_job_and_draft_together(open_draft: Store) -> None:
    assert open_draft.skip_job(1)
    assert (open_draft.job(1).status, open_draft.draft(1).status) == ("skipped", "cancelled")
    assert not open_draft.skip_job(1)


@pytest.mark.parametrize(
    "status", ["creating", "unclear", "created", "unconfirmed", "sent", "manual"]
)
def test_a_draft_that_may_be_in_gmail_is_never_replaced(open_draft, status) -> None:
    open_draft.set_draft_status(1, status)
    assert not open_draft.save_draft(1, LETTER, "new hash")
    assert not open_draft.cancel_draft(1, 7)
    open_draft.skip_job(1)
    assert open_draft.draft(1).status == status


def test_two_programs_cannot_both_claim(tmp_path, make_job) -> None:
    """For example when `start` runs in two windows."""
    first, second = Store(tmp_path / "agent.db"), Store(tmp_path / "agent.db")
    first.add_job(make_job())
    first.set_status(1, "offered")
    first.save_draft(1, LETTER, "hash")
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


def everything(store: Store) -> list[str]:
    """What is stored about the openings, without the days on which they were seen."""
    with store._db as db:
        return [
            str({name: row[name] for name in row.keys() if name not in {"seen_at", "text_gone_at"}})  # noqa: SIM118
            for table in ("jobs", "events", "listings")
            for row in db.execute(f"SELECT * FROM {table} ORDER BY 1")
        ]


@pytest.mark.parametrize("status", ["new", "rejected"])
@pytest.mark.parametrize("empty", ["", " \n "])
def test_a_page_that_lost_its_text_loses_nothing_that_is_known(
    store, make_job, make_assessment, status, empty
) -> None:
    """It can be incomplete for a day. There is only no draft for it until then."""
    store.add_job(first_party(make_job))
    store.save_evaluation(1, make_assessment(), Decision(keep=False, score=10))
    store.set_status(1, status, "too many hours")
    before = everything(store)
    assert not store.job(1).is_text_gone

    for _ in range(2):
        store.add_job(first_party(make_job, description=empty))
        assert store.job(1).is_text_gone
        assert everything(store) == before, "nothing is forgotten, and nothing is judged again"
        with store._db as db:
            db.execute("UPDATE jobs SET text_gone_at = '2026-12-01 08:00:00'")
    store.add_job(first_party(make_job, description=empty))
    (since,) = store._db.execute("SELECT text_gone_at FROM jobs").fetchone()
    assert since == "2026-12-01 08:00:00", "the first day without a text counts"
    store.add_job(make_job(source="adzuna", provider_id="adzuna:7"))
    assert store.job(1).is_text_gone, "a copy elsewhere says nothing about the company's page"

    store.add_job(first_party(make_job))
    assert not store.job(1).is_text_gone, "the page shows it again"
    assert (store.job(1).status, store.job(1).decision.score) == (status, 10)


@pytest.mark.parametrize("status", ["new", "rejected"])
def test_another_text_after_an_empty_page_is_judged_again(
    store, make_job, make_assessment, status
) -> None:
    store.add_job(first_party(make_job))
    store.save_evaluation(1, make_assessment(), Decision(keep=False, score=10))
    store.set_status(1, status)
    store.add_job(first_party(make_job, description=""))
    store.add_job(first_party(make_job, description="Apply on our website"))
    stored = store.job(1)
    assert (stored.status, stored.decision, stored.is_text_gone) == ("new", None, False)
    assert stored.job.description == "Apply on our website"


def test_an_offer_whose_page_lost_its_text_stays_marked_until_there_is_one(store, make_job) -> None:
    """Also on the next day, when the empty page looks the same as the day before."""
    store.add_job(first_party(make_job))
    store.set_status(1, "offered")
    store.save_draft(1, LETTER, "hash")
    for _ in range(3):
        store.add_job(first_party(make_job, description=""))
        assert store.job(1).is_text_gone and store.job(1).status == "offered"
        assert store.draft(1).approval is None, "what was approved was for the old text"
    edits = store._db.execute("SELECT COUNT(*) FROM events WHERE kind = 'edited'").fetchone()[0]
    assert edits == 1, "one change, and not one for each day"
    store.add_job(first_party(make_job, description="Python and SQL"))
    stored = store.job(1)
    assert (stored.job.description, stored.is_text_gone) == ("Python and SQL", False)


@pytest.mark.parametrize("status", ["skipped", "applied"])
def test_an_empty_page_changes_no_answer_of_the_student(store, make_job, status) -> None:
    store.add_job(first_party(make_job))
    store.set_status(1, status)
    before = everything(store)
    store.add_job(first_party(make_job, description=""))
    assert everything(store) == before


@pytest.mark.parametrize("status", ["new", "offered"])
def test_a_listing_that_moves_to_a_page_without_a_text_is_marked(store, make_job, status) -> None:
    """The company closes it on one of its pages, and shows it on another one without a text."""
    pages = [("greenhouse", "Acme"), ("lever", "Acme")]
    store.add_search_results([first_party(make_job)], complete=pages)
    moved = make_job(source="lever", provider_id="lever:1", description="")
    store.add_search_results([moved], complete=pages)
    assert store.job(1).is_text_gone and store.listing_state(1) == "listed"
    store.set_status(1, status)
    store.add_search_results([moved.model_copy(update={"description": "New"})], complete=pages)
    assert (store.job(1).job.description, store.job(1).is_text_gone) == ("New", False)


@pytest.mark.parametrize("status", ["skipped", "applied"])
def test_a_listing_the_student_is_done_with_is_left_alone(store, make_job, status) -> None:
    store.add_job(first_party(make_job))
    store.set_status(1, status)
    store.add_job(first_party(make_job, description="Edited"))
    stored = store.job(1)
    assert stored.status == status
    assert stored.job.description != "Edited"


@pytest.fixture
def previewed(store, make_job, make_assessment) -> Store:
    """Listing 1 of the company's own page is offered, and message 7 shows the preview."""
    store.add_job(first_party(make_job))
    store.save_evaluation(1, make_assessment(), Decision(keep=True, score=80))
    store.set_status(1, "offered")
    store.save_draft(1, LETTER, "hash")
    store.link_draft_message(1, 7)
    return store


@pytest.mark.parametrize("draft_status", ["draft", "failed"])
@pytest.mark.parametrize(
    "change",
    [{"description": "Apply on our website"}, {"description": ""}, {"location": "London"},
     {"title": "Java Intern"}],
)  # fmt: skip
def test_an_offer_that_the_company_edits_needs_a_new_preview(
    previewed, make_job, draft_status, change
) -> None:
    previewed.set_draft_status(1, draft_status)
    previewed.add_job(first_party(make_job))
    assert previewed.draft(1).approval == "hash", "the same text changes nothing"
    assert not previewed.was_edited_since(1, "offered")

    previewed.add_job(first_party(make_job, **change))
    stored, draft = previewed.job(1), previewed.draft(1)
    assert stored.job == first_party(make_job, **change), "the newest text counts"
    assert (stored.status, stored.decision.score) == ("offered", 80), "it stays an offer"
    assert previewed.claim_draft(1, 7, "hash") == "changed"
    assert draft.letter == LETTER, "what was shown stays"
    assert previewed.was_edited_since(1, "offered")

    # The student looks at the new text and says yes to that.
    previewed.save_draft(1, LETTER, "new hash")
    previewed.link_draft_message(1, 8)
    assert previewed.claim_draft(1, 8, "new hash") == "claimed"
    previewed.mark_created(1, "r-1", "m1")
    assert not previewed.was_edited_since(1, "created")
    previewed.add_job(first_party(make_job, description="Once more"))
    assert previewed.was_edited_since(1, "created")
    assert previewed.draft(1).status == "created", "what is in Gmail stays as it is"


def test_an_offer_without_a_preview_follows_the_company_too(store, make_job) -> None:
    store.add_job(first_party(make_job))
    store.set_status(1, "offered")
    store.add_job(first_party(make_job, description="Edited"))
    assert store.job(1).job.description == "Edited" and store.draft(1) is None


@pytest.mark.parametrize(
    "sql",
    ["closed_at = CURRENT_TIMESTAMP", "closes_on = date('now', '-1 day')",
     "seen_at = datetime('now', '-31 days')"],
)  # fmt: skip
def test_a_listing_that_is_not_open_any_more_is_not_claimed(previewed, sql) -> None:
    with previewed._db as db:
        db.execute(f"UPDATE jobs SET {sql}")
    assert previewed.claim_draft(1, 7, "hash") == "changed"
    assert previewed.draft(1).status == "draft"


def test_a_listing_that_was_closed_for_a_day_needs_a_new_preview(previewed, make_job) -> None:
    previewed.add_search_results([], complete=[("greenhouse", "Acme")])
    assert previewed.listing_state(1) == "closed"
    previewed.add_job(first_party(make_job))
    assert previewed.listing_state(1) == "listed"
    assert previewed.claim_draft(1, 7, "hash") == "changed"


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


# --- How long an opening counts as listed ---

EXPIRED = "-31 days"


def last_seen(store: Store, age: str, job_id: int = 1) -> None:
    """`age` is an SQLite modifier such as '-31 days'."""
    with store._db:
        store._db.execute(
            "UPDATE jobs SET seen_at = datetime('now', ?) WHERE id = ?", (age, job_id)
        )


@pytest.mark.parametrize(
    ("days", "seconds", "is_open"),
    [(29, 0, True), (30, 60, True), (30, -1, False), (31, 0, False), (90, 0, False)],
)
def test_an_opening_stays_open_for_30_days(store, make_job, days, seconds, is_open) -> None:
    store.add_job(make_job())
    with store._db:
        store._db.execute(
            "UPDATE jobs SET seen_at = datetime('now', ?, ?)",
            (f"-{days} days", f"{seconds:+d} seconds"),
        )
    assert bool(store.open_jobs()) is is_open
    assert store.job(1), "a closed opening stays stored"


def copy_on_adzuna(make_job, **changes):
    values = {"source": "adzuna", "provider_id": "adzuna:7", "url": "https://adzuna.pl/details/7"}
    return make_job(**values | changes)


def test_an_opening_is_back_when_the_company_lists_it(store, make_job) -> None:
    store.add_job(copy_on_adzuna(make_job))
    store._db.execute("UPDATE events SET at = '2026-01-02 03:04:05'")
    last_seen(store, EXPIRED)
    assert store.open_jobs() == []
    assert not store.add_job(first_party(make_job)), "it is not a new opening"
    [stored] = store.open_jobs()
    assert stored.id == 1
    events = store._db.execute("SELECT kind, at FROM events").fetchall()
    assert [tuple(event) for event in events] == [("found", "2026-01-02 03:04:05")]


def test_a_copy_says_nothing_about_an_opening_that_the_company_lists_itself(
    store, make_job
) -> None:
    """Search engines go on showing what is long gone."""
    store.add_job(first_party(make_job))
    last_seen(store, EXPIRED)
    assert not store.add_job(copy_on_adzuna(make_job)), "it is not a new opening"
    assert store.open_jobs() == [] and store.listing_state(1) == "unseen"
    store.add_job(copy_on_adzuna(make_job, title="Java Intern", provider_id="adzuna:8"))
    last_seen(store, EXPIRED, 2)
    store.add_job(copy_on_adzuna(make_job, title="Java Intern", provider_id="adzuna:8"))
    assert [stored.id for stored in store.open_jobs()] == [2], "this one has no other page"


@pytest.mark.parametrize("status", ["rejected", "offered", "skipped", "applied"])
def test_a_copy_does_not_change_what_was_decided(store, make_job, make_assessment, status) -> None:
    store.add_job(first_party(make_job))
    store.save_evaluation(1, make_assessment(), Decision(keep=True, score=90))
    store.set_status(1, "offered")
    store.save_draft(1, LETTER, "hash")
    store.link_draft_message(1, 7)
    store.set_status(1, status)
    last_seen(store, EXPIRED)
    tables = ("jobs", "drafts", "events")

    def content() -> list[dict]:
        rows = [dict(row) for name in tables for row in store._db.execute(f"SELECT * FROM {name}")]
        return [{key: row[key] for key in row if key != "seen_at"} for row in rows]

    before = content()
    store.add_job(copy_on_adzuna(make_job, description="Another text"))
    assert content() == before
    assert store.open_jobs() == [], "only an undecided opening is read again"


@pytest.mark.parametrize(
    "changes", [{"location": "Kraków"}, {"source": "greenhouse", "provider_id": "greenhouse:2"}]
)
def test_a_different_opening_does_not_bring_the_old_one_back(store, make_job, changes) -> None:
    store.add_job(first_party(make_job))
    last_seen(store, EXPIRED)
    assert store.add_job(copy_on_adzuna(make_job, **changes))
    assert [stored.id for stored in store.open_jobs()] == [2]
