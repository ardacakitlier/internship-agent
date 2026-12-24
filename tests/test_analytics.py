"""The numbers of the analytics page: what counts, when, and when a number would mislead."""

from datetime import UTC, datetime, timedelta

import pytest

from internship_agent.budget import AiBudget, Attempt
from internship_agent.dashboard.positions import position_of
from internship_agent.models import Letter
from internship_agent.store import HISTORY_SINCE, Store, Tokens
from tests_support import NOW

LETTER = Letter(subject="Hello", body="Text")
YESTERDAY = NOW - timedelta(days=1)


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


@pytest.fixture
def happen(agent: Store):
    """happen(job, "found", moment): the last event of this kind took place then."""

    def set_time(job: int, kind: str, moment: datetime) -> None:
        agent._db.execute(
            """UPDATE events SET at = ? WHERE id =
               (SELECT MAX(id) FROM events WHERE job_id = ? AND kind = ?)""",
            (stamp(moment), job, kind),
        )
        agent._db.commit()

    return set_time


@pytest.fixture
def apply(add, agent: Store):
    """A submitted application, made on the company's website unless it is an email."""

    def build(moment: datetime = YESTERDAY, by_email: bool = False, **changes) -> int:
        job = add(status="offered", **changes)
        agent.save_draft(job, "jobs@example.com" if by_email else None, LETTER, "hash")
        agent.mark_applied(job, "sent" if by_email else "manual")
        agent._db.execute("UPDATE drafts SET updated_at = ? WHERE job_id = ?", (stamp(moment), job))
        agent._db.commit()
        return job

    return build


@pytest.fixture
def note(agent: Store, happen):
    """The student presses a button: note(job, "interview", moment). Below which message, if not
    below the newest one, is said by its number."""

    def press(job: int, stage: str | None, moment: datetime = NOW, message: int = 100) -> None:
        assert agent.set_stage(job, stage, message)
        happen(job, stage or "waiting", moment)

    return press


def course(ask) -> dict[str, tuple[int, int | None]]:
    return {one["step"]: (one["count"], one["percent"]) for one in ask("analytics")["course"]}


# --- How far listings get ---


def test_nothing_is_counted_before_the_first_search(ask) -> None:
    view = ask("analytics")
    assert view["first_day"] is None
    assert [one["count"] for one in view["course"]] == [0] * 7
    assert view["answers"] == {
        "median_days": None, "fastest_days": None, "slowest_days": None, "to_read": 0,
        "waiting": 0, "patience_days": 14, "overdue": [],
    }  # fmt: skip
    assert view["companies"] == view["positions"] == view["sources"] == []
    assert view["weeks"] == view["months"] == []
    assert view["ai"]["usd_per_application"] is None


def test_every_step_is_a_part_of_an_earlier_one(add, apply, note, agent: Store, ask) -> None:
    add()
    add(status="rejected")
    agent.skip_job(add(status="offered"))
    letter = add(status="offered")
    agent.save_draft(letter, None, LETTER, "hash")
    apply()
    note(apply(), "interview")
    steps = [
        (one["step"], one["count"], one["base"], one["base_count"])
        for one in ask("analytics")["course"]
    ]
    assert steps == [
        ("found", 6, None, None),
        ("suggested", 4, "found", 6),
        ("letter", 3, "suggested", 4),
        ("applied", 2, "suggested", 4),
        ("answered", 1, "applied", 2),
        ("interview", 1, "applied", 2),
        ("job_offer", 0, "applied", 2),
    ]


def test_the_numbers_are_those_of_the_other_pages(add, apply, note, agent: Store, ask) -> None:
    agent.skip_job(add(status="offered"))
    unknown = add(status="offered")
    agent.save_draft(unknown, "jobs@example.com", LETTER, "hash")
    agent.set_draft_status(unknown, "unconfirmed")
    agent.skip_job(unknown)
    note(apply(), "rejection")
    asked = apply()
    agent.add_reply("one", "interview", NOW, asked, 7)
    view = ask("analytics")
    counts = {one["step"]: one["count"] for one in view["course"]}
    assert counts["found"] == ask("overview")["discovered"]["total"]
    assert counts["suggested"] == ask("applications")["total"] == 4
    assert counts["applied"] == ask("applications", group="submitted")["total"] == 2
    to_read = ask("applications", group="open_reply")["total"]
    assert view["answers"]["to_read"] == to_read == 1


def test_a_percentage_needs_ten_cases(apply, note, ask) -> None:
    for _ in range(9):
        note(apply(), "rejection")
    assert course(ask)["answered"] == (9, None), "one more would change it by ten points"
    apply()
    assert course(ask)["answered"] == (9, 90)
    assert course(ask)["job_offer"] == (0, 0)


def test_an_interview_counts_after_it_led_to_something(apply, note, ask) -> None:
    for end in ("rejection", "job_offer"):
        job = apply()
        note(job, "interview", ago(3))
        note(job, end)
    counts = {step: count for step, (count, _) in course(ask).items()}
    assert (counts["answered"], counts["interview"], counts["job_offer"]) == (2, 2, 1)


def test_a_step_that_nobody_recorded_is_not_made_up(apply, note, ask) -> None:
    note(apply(), "job_offer")
    counts = {step: count for step, (count, _) in course(ask).items()}
    assert (counts["interview"], counts["job_offer"]) == (0, 1)


def test_what_the_student_takes_back_does_not_count(apply, note, ask) -> None:
    job = apply()
    note(job, "interview", ago(3))
    note(job, None, ago(2))
    assert course(ask)["answered"][0] == course(ask)["interview"][0] == 0
    note(job, "rejection")
    view = ask("analytics")
    assert course(ask)["interview"][0] == 0, "it was a mistake"
    assert view["answers"]["slowest_days"] == 1, "counted to the answer that holds"


def test_a_guess_is_not_an_answer(apply, agent: Store, ask) -> None:
    agent.add_reply("one", "job_offer", NOW, apply(ago(20)), 7)
    view = ask("analytics")
    assert course(ask)["answered"][0] == 0
    assert (view["answers"]["to_read"], view["answers"]["overdue"]) == (1, [])


# --- How long answers take ---


def test_an_answer_took_as_long_as_the_company_did(apply, note, agent: Store, ask) -> None:
    """Not until the student pressed the button, and not only until the automatic receipt."""
    job = apply(ago(10))
    agent.add_reply("receipt", "received", ago(10), job)
    agent.add_reply("invitation", "interview", ago(6), job, 7)
    note(job, "interview", ago(2))
    agent.add_reply("later", "rejection", ago(1), job, 8)
    note(job, "rejection", ago(1))
    answers = ask("analytics")["answers"]
    assert (answers["fastest_days"], answers["slowest_days"]) == (4, 4)


def test_an_email_that_was_no_answer_is_not_used_later(apply, note, agent: Store, ask) -> None:
    """The company calls after a week. What it wrote before was dismissed in three ways."""
    for dismiss in ("nothing new", "still waiting", "taken back"):
        job = apply(ago(20))
        agent.add_reply(dismiss, "unclear", ago(15), job, 7)
        if dismiss == "nothing new":
            agent.settle_replies(job, 7)
        else:
            if dismiss == "taken back":
                note(job, "interview", ago(14.5))
                agent.add_reply("told, not asked", "unclear", ago(14.2), job)
            note(job, None, ago(14))
        note(job, "rejection", ago(10))
    answers = ask("analytics")["answers"]
    assert (answers["fastest_days"], answers["slowest_days"]) == (10, 10)


def test_of_several_emails_the_one_that_was_meant_counts(apply, note, agent: Store, ask) -> None:
    invited = apply(ago(20))
    agent.add_reply("invitation", "interview", ago(17), invited, 7)
    agent.add_reply("newsletter", "unclear", ago(12), invited, 8)
    note(invited, "interview", ago(11))
    unclear = apply(ago(20))
    agent.add_reply("form", "unclear", ago(15), unclear, 9)
    agent.add_reply("no answer yet to this", "unclear", ago(12), unclear, 10)
    note(unclear, "rejection", ago(11), message=9)
    answers = ask("analytics")["answers"]
    assert (answers["fastest_days"], answers["slowest_days"]) == (3, 5)


def test_a_later_email_leaves_the_judgement_of_the_first(apply, note, agent: Store, ask) -> None:
    job = apply(ago(20))
    agent.add_reply("invitation", "unclear", ago(17), job, 7)
    note(job, "interview", ago(16), message=7)
    agent.add_reply("directions", "unclear", ago(12), job, 8)
    agent.settle_replies(job, 8)
    assert ask("analytics")["answers"]["slowest_days"] == 3


def test_without_an_email_the_note_counts(apply, note, agent: Store, ask) -> None:
    job = apply(ago(10))
    agent.add_reply("receipt", "received", ago(9), job)
    agent.add_reply("bounce", "undelivered", ago(8), job)
    note(job, "interview", ago(3))
    note(apply(ago(5)), "rejection", ago(1))
    note(apply(ago(1)), "rejection", ago(3))  # The application was recorded after its answer.
    answers = ask("analytics")["answers"]
    assert (answers["fastest_days"], answers["median_days"], answers["slowest_days"]) == (0, 4, 7)


def test_after_two_weeks_an_application_is_overdue(apply, note, ask) -> None:
    apply(ago(14))
    older = apply(ago(15), title="Data Intern", company="Lumen")
    oldest = apply(ago(40))
    note(apply(ago(60)), "rejection")
    answers = ask("analytics")["answers"]
    assert answers["waiting"] == 1
    assert [(one["job_id"], one["days"]) for one in answers["overdue"]] == [
        (oldest, 40), (older, 15),
    ]  # fmt: skip
    assert answers["overdue"][1]["title"] == "Data Intern"
    assert answers["overdue"][1]["company"] == "Lumen"


# --- Groups ---


def test_a_company_is_one_company_however_it_is_written(add, apply, note, ask) -> None:
    add(company="Lumen")
    note(apply(company="ACME Sp. z o.o."), "interview")
    note(apply(company="Acme"), "rejection")
    add(company="Acme")
    add(company="")
    view = ask("analytics")
    assert view["companies"] == [
        {"name": "Acme", "search": "acme", "listings": 3, "suggested": 2, "applied": 2,
         "answered": 2, "interviews": 1},
        {"name": "Lumen", "search": "lumen", "listings": 1, "suggested": 0, "applied": 0,
         "answered": 0, "interviews": 0},
    ]  # fmt: skip
    assert view["without_company"] == 1


def test_a_company_in_another_script_keeps_its_own_group(add, ask) -> None:
    add(company="Компанія")
    add(company="Фірма")
    assert {one["name"] for one in ask("analytics")["companies"]} == {"Компанія", "Фірма"}


def test_searching_for_a_company_finds_every_spelling(add, ask) -> None:
    names = "Żabka Sp. z o.o.", "Żabka Sp. z o.o.", "ZABKA", "Nord & Co, Inc.", "NORD-CO", "Фірма"
    for company in names:
        add(company=company)
    companies = ask("analytics")["companies"]
    assert [one["listings"] for one in companies] == [3, 2, 1]
    for one in companies:
        assert ask("jobs", q=one["search"])["total"] == one["listings"], one["name"]


def test_positions_and_sources_are_grouped_too(add, apply, ask) -> None:
    add(title="Data Engineering Intern", source="adzuna")
    add(title="Data Analyst Intern", source="adzuna")
    apply(title="Backend Intern", source="lever")
    view = ask("analytics")

    def listings(groups: list[dict]) -> list[tuple[str, int]]:
        return [(one["name"], one["listings"]) for one in groups]

    assert listings(view["positions"]) == [("backend", 1), ("data", 2)], "applications come first"
    assert listings(view["sources"]) == [("lever", 1), ("adzuna", 2)]


@pytest.mark.parametrize(
    ("title", "position"),
    [
        ("Software Engineer Intern AI/ML - Warsaw (2027)", "ai"),
        ("Paid Internship in AI Application Team (f/m)", "ai"),
        ("(AI-native) DevOps Engineer Intern", "infrastructure"),
        ("Software Engineering Intern – Data Ingestion & Platform Infrastructure", "data"),
        ("Stażysta ds. analizy danych", "data"),
        ("Płatny staż w dziale IT - .NET developer w obszarze PLM (k/m)", "backend"),
        ("Płatny staż w dziale IT - Wsparcie w obszarze CAX/PLM (k/m)", "support"),
        ("Full-Stack Intern (Front-End Leaning)", "fullstack"),
        ("Front end intern", "frontend"),
        ("Mobile QA Intern", "testing"),
        ("Stażysta / Stażystka ds. testów", "testing"),
        ("Praktyki: administracja systemami", "infrastructure"),
        ("C++ Intern", "software"),
        ("Javascript Intern", "software"),
        ("Cybersecurity Trainee", "security"),
        ("Płatny Staż w zespole Marketingu Handlowego Elektronarzędzi (k/m)", "other"),
        ("Trainee attorney-at-law", "other"),
        ("Internship: make it happen", "other"),
        ("Contest Manager Intern", "other"),
        ("", "other"),
    ],
)
def test_the_position_is_read_from_the_title(title: str, position: str) -> None:
    assert position_of(title) == position


# --- Weeks and months ---


def test_a_week_begins_on_monday_in_warsaw(add, happen, apply, note, ask) -> None:
    first, second = add(), add()
    happen(first, "found", datetime(2026, 12, 20, 22, 59, tzinfo=UTC))  # still Sunday
    happen(second, "found", datetime(2026, 12, 20, 23, 0, tzinfo=UTC))  # Monday, 00:00
    job = apply(datetime(2026, 12, 14, 9, 0, tzinfo=UTC))
    happen(job, "found", datetime(2026, 12, 9, 9, 0, tzinfo=UTC))
    happen(job, "offered", datetime(2026, 12, 13, 9, 0, tzinfo=UTC))
    note(job, "rejection", datetime(2026, 12, 21, 9, 0, tzinfo=UTC))
    names = ("first_day", "last_day", "found", "suggested", "applied", "answered")
    weeks = [tuple(week[name] for name in names) for week in ask("analytics")["weeks"]]
    assert weeks == [
        ("2026-12-07", "2026-12-13", 1, 1, 0, 0),
        ("2026-12-14", "2026-12-20", 1, 0, 1, 0),
        ("2026-12-21", "2026-12-23", 1, 0, 0, 1),
    ]


def test_months_have_their_own_length(add, happen, ask) -> None:
    happen(add(), "found", datetime(2026, 9, 30, 21, 59, tzinfo=UTC))
    happen(add(), "found", datetime(2026, 9, 30, 22, 0, tzinfo=UTC))  # October in Warsaw
    months = ask("analytics")["months"]
    assert [(one["first_day"], one["last_day"], one["found"]) for one in months] == [
        ("2026-09-01", "2026-09-30", 1), ("2026-10-01", "2026-10-31", 1),
        ("2026-11-01", "2026-11-30", 0), ("2026-12-01", "2026-12-23", 0),
    ]  # fmt: skip


def test_only_the_last_twelve_are_shown(add, happen, ask) -> None:
    happen(add(), "found", ago(800))
    view = ask("analytics")
    assert (len(view["weeks"]), len(view["months"])) == (12, 12)
    assert view["months"][0]["first_day"] == "2026-01-01"
    assert sum(one["found"] for one in view["months"]) == 0
    assert view["course"][0]["count"] == 1, "the totals know everything"


def test_a_time_that_was_recorded_only_in_part_is_left_out(add, agent: Store, ask) -> None:
    """An older version ran before, so the first week and month would look too quiet."""
    add()
    agent.set_meta(HISTORY_SINCE, "2026-12-09 08:00:00")
    view = ask("analytics")
    assert view["first_day"] == "2026-12-10"
    assert [week["first_day"] for week in view["weeks"]] == ["2026-12-14", "2026-12-21"]
    assert view["months"] == []


def test_a_late_confirmed_email_counts_in_the_week_it_left(apply, agent: Store, ask) -> None:
    job = apply(NOW, by_email=True)
    agent._db.execute(
        "INSERT INTO events (job_id, kind, at) VALUES (?, 'sending', ?)", (job, stamp(ago(9)))
    )
    agent._db.execute("UPDATE events SET at = ? WHERE kind = 'found'", (stamp(ago(9)),))
    agent._db.commit()
    assert [week["applied"] for week in ask("analytics")["weeks"]] == [1, 0]
    assert ask("overview")["applied_last_7_days"] == 0, "the overview uses the same time"


# --- What the AI costs ---


def test_the_cost_of_the_ai_is_split_by_its_work(apply, happen, agent, make_settings, ask) -> None:
    ask.env = {"AI_MODE": "economy", "AI_PRICES": "claude-haiku-5-5:1/5"}
    settings = make_settings(**ask.env)

    def use(moment: datetime, operation: str, model: str, requests: int = 1) -> None:
        budget = AiBudget(agent, settings, lambda: moment)
        attempts = [Attempt(model, Tokens(1000, 200))] * requests
        budget.finish(budget.reserve(operation, model), "ok", attempts)

    happen(apply(), "found", ago(8))
    apply()
    use(ago(8), "assessment", "claude-haiku-5-5")
    use(NOW, "assessment", "claude-haiku-5-5", requests=2)  # The first answer was no use.
    use(NOW, "letter", "a-model-without-a-price")
    use(NOW, "revision", "claude-haiku-5-5")
    agent.add_cache_hit("assessment", "claude-haiku-5-5", NOW.isoformat())
    view = ask("analytics")
    cost = pytest.approx(0.002)
    assert view["ai"] == {
        "has_prices": True,
        "requests": 5,
        "cost": {"usd": pytest.approx(0.008), "calls_without_price": 1},
        "usd_per_application": pytest.approx(0.004),
        "operations": [
            {"operation": "assessment", "count": 2, "usd_each": pytest.approx(0.003),
             "cost": {"usd": pytest.approx(0.006), "calls_without_price": 0}},
            {"operation": "letter", "count": 1, "usd_each": None,
             "cost": {"usd": None, "calls_without_price": 1}},
            {"operation": "revision", "count": 1, "usd_each": cost,
             "cost": {"usd": cost, "calls_without_price": 0}},
        ],
    }  # fmt: skip
    assert [week["ai_requests"] for week in view["weeks"]] == [1, 4]
    assert view["weeks"][1]["ai_cost"] == {"usd": pytest.approx(0.006), "calls_without_price": 1}


def test_without_a_price_there_is_no_cost_per_application(
    apply, agent: Store, make_settings, ask
) -> None:
    ask.env = {"AI_MODE": "economy"}
    apply()
    budget = AiBudget(agent, make_settings(**ask.env), lambda: NOW)
    budget.finish(budget.reserve("letter", "model"), "ok", [Attempt("model", Tokens(1, 1))])
    ai = ask("analytics")["ai"]
    assert (ai["has_prices"], ai["cost"]["usd"], ai["usd_per_application"]) == (False, None, None)
