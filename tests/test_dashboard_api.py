"""The dashboard's API: what it answers, and what it must never do."""

import sqlite3
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from fake_google import signed_in
from internship_agent.agenda import WARSAW, CalendarEvent
from internship_agent.budget import AiBudget, Attempt
from internship_agent.cv import load_details
from internship_agent.cv_files import CvFiles, plan_cv
from internship_agent.dashboard.api import create_app
from internship_agent.dashboard.queries import ReadOnlyStore
from internship_agent.dashboard.views import web_link
from internship_agent.models import Letter
from internship_agent.profile import load_profile
from internship_agent.scoring import decide
from internship_agent.settings import CallLimits
from internship_agent.store import (
    CALENDAR_FAILED_AT,
    CV_IN_USE,
    HISTORY_SINCE,
    LINKED_CALENDAR,
    REPLIES_FAILED_AT,
    REPLIES_READ_AT,
    Store,
    Tokens,
)
from internship_agent.transit import table_path, write_table
from tests_support import NOW

READS = (
    "overview", "jobs", "jobs/filters", "jobs/1", "applications", "calendar", "commute", "skills",
    "cv", "cv?listing=1", "analytics", "usage", "profile", "settings", "health",
)  # fmt: skip
LETTER = Letter(subject="SECRET-SUBJECT", body="SECRET-BODY")


def titles(page: dict) -> list[str]:
    return [item["title"] for item in page["items"]]


# --- Without data ---


def test_nothing_is_created_before_the_first_search(tmp_path: Path, ask) -> None:
    for path in ("overview", "jobs", "jobs/filters", "applications", "usage", "settings"):
        ask(path)
    assert not (tmp_path / "private" / "agent.db").exists()
    assert ask("health")["has_database"] is False


def test_empty_answers_are_complete(ask) -> None:
    assert ask("jobs") == {"items": [], "total": 0, "page": 1, "page_size": 25, "pages": 0}
    overview = ask("overview")
    assert overview["discovered"] == {"total": 0, "last_7_days": 0, "per_day": []}
    assert overview["last_search"] is None
    assert set(overview["applications"].values()) == {0}


def test_a_missing_or_broken_profile_is_explained(home: Path, agent, add, ask) -> None:
    add()
    path = home / "private" / "profile.yaml"
    path.write_text("name: [oops", encoding="utf-8")
    assert ask("profile", expect=503)["error"]["code"] == "profile_invalid"
    path.unlink()
    assert ask("profile", expect=404)["error"]["code"] == "profile_missing"
    assert ask("overview")["first_name"] is None
    assert ask("jobs/1")["match"]["level"] == "strong"


# --- Listings ---


def test_jobs_are_split_into_pages(add, ask) -> None:
    for score in (50, 60, 70, 80, 90):
        add(score)
    first = ask("jobs", page_size=2)
    assert (first["total"], first["pages"]) == (5, 3)
    seen = [item["match"]["score"] for n in (1, 2, 3) for item in
            ask("jobs", page_size=2, page=n)["items"]]  # fmt: skip
    assert seen == [90, 80, 70, 60, 50]
    assert ask("jobs", page_size=2, page=9)["items"] == []


def test_search_ignores_case_accents_and_word_order(add, ask) -> None:
    add(title="Staż w dziale IT", company="Zmyślona Łódź")
    add(title="Python Intern", company="Acme")
    assert titles(ask("jobs", q="lodz STAZ")) == ["Staż w dziale IT"]
    assert titles(ask("jobs", q="acme python")) == ["Python Intern"]
    assert ask("jobs", q="acme staż")["total"] == 0


@pytest.mark.parametrize("text", ["' OR 1=1 --", "%", "_", '"; DROP TABLE jobs; --', "\\", "\x00"])
def test_what_the_visitor_types_is_never_sql(add, ask, text: str) -> None:
    add()
    assert ask("jobs", q=text)["total"] == 0
    assert ask("applications", q=text)["total"] == 0
    assert ask("jobs", location=text)["total"] == 0
    assert ask("jobs")["total"] == 1


def test_filters_work_together(add, ask) -> None:
    add(90, title="A", is_remote=True, location="Remote, Poland")
    add(70, title="B", location="Warszawa, Wola", status="offered")
    add(40, title="C", location="Warszawa, Wola", status="rejected", keep=False)
    add(None, title="D", location="Warszawa, Wola")
    assert titles(ask("jobs", workplace="remote")) == ["A"]
    assert titles(ask("jobs", location="Warszawa, Wola")) == ["B", "C", "D"]
    assert titles(ask("jobs", min_score=60)) == ["A", "B"], "no score is not a low score"
    assert titles(ask("jobs", status=["offered", "rejected"])) == ["B", "C"]
    assert titles(ask("jobs", workplace="office", min_score=60, status="offered")) == ["B"]
    options = ask("jobs/filters")
    assert options["locations"] == [
        {"value": "Warszawa, Wola", "count": 3}, {"value": "Remote, Poland", "count": 1},
    ]  # fmt: skip
    assert options["statuses"] == {
        "new": 2, "offered": 1, "applied": 0, "skipped": 0, "rejected": 1,
    }  # fmt: skip


def test_unknown_values_come_last_in_both_orders(add, ask) -> None:
    add(None, title="unknown", company="", posted_at=None)
    # The same moment is written in different time zones by different sources.
    add(60, title="first", company="Ąbc", posted_at="2026-12-01T10:00:00+02:00")
    add(90, title="second", company="Zet", posted_at="2026-12-01T09:00:00Z")
    for sort in ("score", "posted", "company"):
        assert titles(ask("jobs", sort=sort, order="asc")) == ["first", "second", "unknown"]
        assert titles(ask("jobs", sort=sort, order="desc")) == ["second", "first", "unknown"]


def test_the_order_of_discovery_survives_a_missing_time(add, agent: Store, ask) -> None:
    for title in ("old", "older times unknown", "new"):
        add(title=title)
    agent._db.execute("UPDATE events SET at = '2026-12-01 08:00:00' WHERE job_id = 1")
    agent._db.execute("DELETE FROM events WHERE job_id = 2")
    agent._db.commit()
    assert titles(ask("jobs", sort="found")) == ["new", "old", "older times unknown"]
    assert ask("jobs/2")["found_at"] is None
    assert ask("jobs/1")["found_at"] == "2026-12-01T08:00:00Z"


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0}, {"page": "x"}, {"page_size": 0}, {"page_size": 101}, {"min_score": 101},
        {"min_score": -1}, {"sort": "id; DROP"}, {"order": "up"}, {"status": "secret"},
        {"workplace": "maybe"}, {"q": "x" * 101}, {"location": "x" * 201},
    ],
)  # fmt: skip
def test_invalid_parameters_are_refused(ask, params) -> None:
    error = ask("jobs", expect=422, **params)["error"]
    assert error["code"] == "invalid_request"
    assert next(iter(params)) in error["message"]


@pytest.mark.parametrize(
    "path", ["usage?days=6", "usage?days=91", "applications?state=hired", "applications?group=x"]
)
def test_other_invalid_parameters(ask, path) -> None:
    ask(path, expect=422)


def test_a_listing_in_detail(add, agent: Store, make_job, ask) -> None:
    job = add(
        72,
        title="Data Intern",
        source="greenhouse",
        description="<script>alert(1)</script> Python",
        weekly_hours=20,
        runs_during_term=True,
        office_address="ul. Przykładowa 1",
        required_languages=[{"code": "PL", "level": "C1"}, {"code": "en", "level": "B2"}],
        commute_minutes=25,
        commute_is_exact=True,
        pros=["Python"],
        cons=["Needs PL C1"],
        by_rules=True,
    )
    agent.add_job(make_job(title="Data Intern", source="adzuna", url="https://example.com/copy"))
    detail = ask(f"jobs/{job}")
    assert detail["description"] == "<script>alert(1)</script> Python", "text, untouched"
    assert detail["match"] == {
        "score": 72, "level": "good", "eligibility": None, "assessed_by": "rules",
    }  # fmt: skip
    assert detail["commute"] == {
        "minutes": 25, "is_exact": True, "campus_minutes": None, "points": None,
        "weekly_hours": 2.5, "is_at_least": True,
    }  # fmt: skip
    # 08:00-14:00 is taken on Monday, so the trip leaves less than one shift there.
    assert [(one["kind"], one["state"], one["text"]["en"]) for one in detail["requirements"]] == [
        ("time", "met", "Needs 20 h a week. The commute leaves 32 of your 36 free hours"),
        ("language", "unmet", "Needs Polish C1, you have A2"),
        ("language", "met", "Needs English B2, you have B2"),
        ("commute", "met", "Commute is 25 min, limit 45"),
    ]
    assert detail["requirements"][1]["text"]["tr"] == "Lehçe C1 istiyor, sende A2"
    assert (detail["weekly_hours"], detail["season"]) == (20, "term")
    assert detail["sources"] == ["adzuna", "greenhouse"]
    assert ask("profile")["availability"]["weekly_hours"] == 36, "the same number on both pages"
    assert [event["kind"] for event in detail["history"]] == ["found"]
    assert detail["application_detail"] is None


def test_unknown_facts_stay_unknown(add, ask) -> None:
    add(None)
    add(75, commute_minutes=30, commute_is_exact=False)
    unread, vague = ask("jobs/1"), ask("jobs/2")
    assert unread["match"] is None and unread["requirements"] is None and unread["commute"] is None
    assert vague["weekly_hours"] is None and vague["season"] is None
    states = [(one["kind"], one["state"]) for one in vague["requirements"]]
    assert states == [("time", "not_stated"), ("commute", "not_stated")]
    assert vague["commute"]["is_exact"] is False


def score_of(ask, job: int) -> dict:
    return ask(f"jobs/{job}")["score"]


def test_the_skills_of_a_listing(add, ask) -> None:
    add(80, title="Intern", description="Python. Java or Kotlin. Django is a plus.")
    assert ask("jobs/1")["skills"] == [
        {"options": ["Python"], "is_optional": False, "yours": "Python", "level": None},
        {"options": ["Java", "Kotlin"], "is_optional": False, "yours": None, "level": None},
        {"options": ["Django"], "is_optional": True, "yours": None, "level": None},
    ]


def test_a_score_explains_itself(add, home: Path, profile, ask) -> None:
    """The parts add up to the score that the agent decided with."""
    data = profile.model_dump(mode="json") | {"skill_levels": {"Python": "beginner"}}
    (home / "private" / "profile.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    ai = add(76, skill_match=80, commute_points=4)
    text = "Python and SQL for the backend. React. Docker is a plus."
    rules = add(58, skill_match=58, by_rules=True, description=text)
    assert score_of(ask, ai) == {"skills": 80, "commute": 4, "minimum": 60, "keywords": None}
    assert score_of(ask, rules) == {
        "skills": 58, "commute": 0, "minimum": 60,
        "keywords": {
            "start": 30,
            "skills": [
                {"options": ["Python"], "is_optional": False, "yours": "Python",
                 "level": "beginner", "worth": 6, "most": 10},
                {"options": ["SQL"], "is_optional": False, "yours": "SQL",
                 "level": None, "worth": 8, "most": 10},
                {"options": ["React"], "is_optional": False, "yours": None,
                 "level": None, "worth": 0, "most": 10},
                {"options": ["Docker"], "is_optional": True, "yours": None,
                 "level": None, "worth": 0, "most": 4},
            ],
            "worth": 14, "asked": 34, "for_skills": 23, "most_for_skills": 55,
            "interests": ["backend"], "for_interests": 5, "most_for_interests": 15,
        },
    }  # fmt: skip
    assert ask("profile")["skill_levels"] == {"Python": "beginner"}


def test_a_score_that_cannot_be_explained(add, home: Path, ask) -> None:
    unread = add(None)
    old = add(70, skill_match=80)  # an older version, which did not store the points
    other_profile = add(76, skill_match=76, by_rules=True, description="Python and SQL")
    broken = add(70, skill_match=80, commute_points=4)
    assert score_of(ask, unread) is None
    assert score_of(ask, broken) is None, "80 - 4 is not 70"
    assert score_of(ask, old)["commute"] == 10
    assert score_of(ask, other_profile)["keywords"] is None, "they would not add up"
    (home / "private" / "profile.yaml").unlink()
    detail = ask(f"jobs/{old}")
    assert (detail["score"], detail["skills"]) == (None, None)


def test_a_summer_internship_fits_any_week(add, ask) -> None:
    """Regression: a full-time summer listing was shown as fitting and called 'no' by the API."""
    add(80, weekly_hours=40, runs_during_term=False)
    add(80, title="Same hours during the term", weekly_hours=40, runs_during_term=True)
    assert [ask(f"jobs/{job}")["requirements"][0]["state"] for job in (1, 2)] == ["met", "unmet"]


def test_a_listing_with_an_unmet_requirement_is_no_strong_match(add, ask) -> None:
    """Regression: a listing for 30 hours and Polish B2 stood on top of the list, as 'strong'."""
    ruled_out = add(95, keep=False, has_conflict=True, eligibility="not_eligible")
    older_version = add(99, keep=False, has_conflict=True)
    asks_for_more = add(85, eligibility="conditional")
    weak = add(30, keep=False, eligibility="unknown")
    listed = ask("jobs", sort="score")["items"]
    assert [job["id"] for job in listed] == [asks_for_more, weak, older_version, ruled_out]
    looks = {job["id"]: (job["match"]["level"], job["match"]["eligibility"]) for job in listed}
    assert looks == {
        ruled_out: ("ruled_out", "not_eligible"), older_version: ("ruled_out", "not_eligible"),
        asks_for_more: ("strong", "conditional"), weak: ("weak", "unknown"),
    }  # fmt: skip
    assert ask("jobs", min_score=90)["total"] == 2, "nothing is hidden"
    overview = ask("overview")
    assert overview["strong_matches"] == 1
    assert [job["id"] for job in overview["top_matches"]] == [asks_for_more], "not by score alone"


def test_a_requirement_shows_the_words_of_the_listing(add, ask) -> None:
    add(80, by_rules=True, description="<b>Fluent Polish</b>. German is a plus.")
    polish, german = ask("jobs/1")["requirements"][1:3]
    assert (polish["quote"], polish["is_optional"]) == ("<b>Fluent Polish</b>", False)
    assert (german["quote"], german["is_optional"]) == ("German is a plus.", True)


def test_a_listing_that_does_not_exist(ask) -> None:
    assert ask("jobs/7", expect=404)["error"]["code"] == "job_not_found"
    ask("jobs/0", expect=422)
    ask("jobs/99999999999999999999", expect=422)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)", " javascript:alert(1)", "data:text/html,x", "file:///C:/secret",
        "vbscript:x", "//example.com", "/local", "", "https://", "https://acme.com@evil.example/",
        "http://[bad",
    ],
)  # fmt: skip
def test_only_web_addresses_become_links(url: str) -> None:
    assert web_link(url) is None


def test_a_normal_link_is_kept() -> None:
    assert web_link("https://example.com/a?b=c#d") == "https://example.com/a?b=c#d"


# --- Applications ---


@pytest.mark.parametrize(
    ("job_status", "draft_status", "state"),
    [
        ("offered", None, "offered"), ("offered", "draft", "draft"),
        ("offered", "failed", "failed"), ("offered", "cancelled", "cancelled"),
        ("offered", "creating", "creating"), ("skipped", "creating", "creating"),
        ("offered", "unclear", "unclear"), ("skipped", "unclear", "unclear"),
        ("offered", "created", "created"), ("skipped", "created", "skipped"),
        ("offered", "unconfirmed", "unconfirmed"), ("skipped", "unconfirmed", "unconfirmed"),
        ("skipped", "cancelled", "skipped"), ("skipped", None, "skipped"),
        ("applied", "sent", "applied"), ("applied", "manual", "applied"),
        ("applied", None, "applied"),
        ("new", None, None), ("rejected", None, None),
    ],
)  # fmt: skip
def test_the_state_of_an_application(add, agent, ask, job_status, draft_status, state) -> None:
    add(status="offered")
    if draft_status:
        agent.save_draft(1, LETTER, "hash")
        agent._db.execute("UPDATE drafts SET status = ?", (draft_status,))
    agent._db.execute("UPDATE jobs SET status = ?", (job_status,))
    agent._db.commit()
    assert ask("jobs/1")["application"] == state
    page = ask("applications")
    assert [item["state"] for item in page["items"]] == ([state] if state else [])
    assert sum(page["states"].values()) == (1 if state else 0)


def test_a_draft_that_is_created_for_too_long_is_unclear(add, agent: Store, ask) -> None:
    """Without any change by the program, because it may have been closed in the middle."""
    add(status="offered", title="Fresh")
    add(status="offered", title="Old")
    for job in (1, 2):
        agent.save_draft(job, LETTER, "hash")
        agent.link_draft_message(job, job)
        assert agent.claim_draft(job, job, "hash") == "claimed"
    with agent._db:
        agent._db.execute(
            "UPDATE drafts SET updated_at = datetime('now', '-3 days') WHERE job_id = 2"
        )
    assert [ask(f"jobs/{job}")["application"] for job in (1, 2)] == ["creating", "unclear"]
    assert titles(ask("applications", state="unclear")) == ["Old"]
    assert ask("overview")["attention"] == {
        "offered": 0, "draft": 0, "created": 0, "failed": 0, "unclear": 1, "unconfirmed": 0,
        "replies": 0, "without_time": 0,
    }  # fmt: skip
    assert ask("jobs", open_match=True)["total"] == 0, "neither may be recommended again"
    assert agent.draft(2).status == "creating", "looking changed nothing"


def test_a_failure_says_why_and_whether_a_retry_is_safe(add, agent: Store, ask) -> None:
    add(status="offered")
    agent.save_draft(1, LETTER, "hash")
    assert ask("jobs/1")["application_detail"]["is_retry_safe"] is None
    agent.link_draft_message(1, 1)
    agent.claim_draft(1, 1, "hash")
    agent.set_draft_status(1, "failed", "login")
    detail = ask("jobs/1")["application_detail"]
    assert (detail["state"], detail["problem"], detail["is_retry_safe"]) == (
        "failed", "login", True,
    )  # fmt: skip
    assert detail["attempted_at"]
    agent.set_draft_status(1, "unclear")
    detail = ask("jobs/1")["application_detail"]
    assert (detail["problem"], detail["is_retry_safe"]) == (None, False)
    agent.mark_created(1, None, None)
    agent.mark_applied(1, "manual")
    job = ask("jobs/1")
    assert job["application_detail"]["attempted_at"] is None
    assert [event["kind"] for event in job["history"]] == [
        "found", "offered", "drafted", "creating", "failed", "unclear", "created", "manual",
    ]  # fmt: skip
    assert job["history"][4]["detail"] == "login"
    assert job["is_history_complete"] is True


def test_an_old_failure_has_a_time_but_no_reason(add, agent: Store, ask) -> None:
    add(status="offered")
    agent.save_draft(1, LETTER, "hash")
    agent.set_draft_status(1, "failed")
    with agent._db:
        agent._db.execute("DELETE FROM events")  # as in a database from before the events
        agent._db.execute("UPDATE drafts SET updated_at = '2026-12-01 10:00:00'")
    job = ask("jobs/1")
    assert job["application_detail"] == {
        "state": "failed", "changed_at": "2026-12-01T10:00:00Z",
        "attempted_at": "2026-12-01T10:00:00Z", "problem": None, "is_retry_safe": True,
        "open_reply": None, "cv_version": None,
    }  # fmt: skip
    assert (job["history"], job["is_history_complete"]) == ([], False)


def test_every_number_that_asks_for_attention_is_the_length_of_its_list(
    add, agent: Store, ask
) -> None:
    states = ["offered"] * 4 + ["draft"] * 3 + ["failed"] * 2
    states += ["unclear"] * 3 + ["created"] * 5 + ["unconfirmed", "sent", "manual"]
    for state in states:
        job = add(status="offered")
        if state != "offered":
            agent.save_draft(job, LETTER, "hash")
        if state in {"failed", "unclear", "unconfirmed"}:
            agent.set_draft_status(job, state)
        elif state == "created":
            agent.mark_created(job, "r-1", "m1")
        elif state in {"sent", "manual"}:
            agent.mark_applied(job, state)
    agent.set_stage(job - 1, "interview", 0)
    agent.add_reply("one", "interview", NOW, job, 1)
    agent.add_reply("two", "rejection", NOW, job, 2)
    agent.add_reply("three", "received", NOW, job - 1)
    attention = ask("overview")["attention"]
    assert attention.pop("replies") == 1, "applications, not emails, and nothing to say about 3"
    assert attention.pop("without_time") == len(ask("calendar")["without_time"]) == 1
    assert ask("applications", group="open_reply")["total"] == 1
    assert attention == {
        "offered": 4, "draft": 3, "created": 5, "failed": 2, "unclear": 3, "unconfirmed": 1,
    }  # fmt: skip
    for state, count in attention.items():
        assert ask("applications", state=state)["total"] == count
    assert ask("applications", state="applied")["total"] == 1
    assert ask("overview")["applied"] == ask("applications", group="submitted")["total"] == 2
    assert ask("applications")["total"] == len(states), "tracked, not sent"


def test_applications_are_filtered_and_counted(add, agent: Store, ask) -> None:
    add(status="offered", title="A", company="Acme")
    add(status="offered", title="B", company="Beta")
    agent.save_draft(2, LETTER, "hash")
    agent.mark_applied(2, "manual")
    page = ask("applications", state="applied")
    assert titles(page) == ["B"] and page["items"][0]["method"] == "unknown"
    assert page["total"] == 1 and page["states"]["offered"] == 1, "counts ignore the filter"
    assert titles(ask("applications", q="acme")) == ["A"]
    assert titles(ask("applications", sort="company", order="asc")) == ["A", "B"]


@pytest.mark.parametrize(
    ("changes", "method", "is_official"),
    [
        ({"description": "Send your CV to jobs@acme.example"}, "email", True),
        ({"description": "Apply only on our careers page. Info: a@acme.example"}, "portal", True),
        ({"description": "Python and SQL"}, "unknown", True),
        # A copy cannot say that the company takes emails.
        ({"source": "adzuna", "description": "Send your CV to a@acme.example"}, "unknown", False),
    ],
)
def test_a_listing_says_how_to_apply_and_nothing_picks_an_address(
    add, ask, changes, method, is_official
) -> None:
    add(status="offered", **{"source": "greenhouse"} | changes)
    detail, (row,) = ask("jobs/1"), ask("applications")["items"]
    assert (detail["method"], row["method"], detail["is_official"]) == (method, method, is_official)
    assert detail.pop("description") == changes["description"], "the listing itself stays whole"
    assert "@acme.example" not in str(detail) + str(row)


def test_a_page_that_lost_its_text_does_not_say_how_to_apply(add, agent: Store, ask) -> None:
    add(status="offered", source="greenhouse", description="Send your CV to jobs@acme.example")
    with agent._db as db:
        db.execute("UPDATE jobs SET text_gone_at = CURRENT_TIMESTAMP")
    assert ask("jobs/1")["method"] == ask("applications")["items"][0]["method"] == "unknown"


def test_an_application_moves_on_only_when_the_student_says_so(add, agent: Store, ask) -> None:
    add(status="offered")
    agent.save_draft(1, LETTER, "hash")
    agent.mark_applied(1, "sent")
    agent.add_reply("one", "received", NOW - timedelta(days=3), 1)
    agent.add_reply("two", "interview", NOW - timedelta(days=2), 1, 7)

    detail = ask("jobs/1")["application_detail"]
    assert (detail["state"], detail["open_reply"]) == ("applied", "interview"), "only a guess"
    assert ask("applications")["items"][0]["open_reply"] == "interview"

    agent.set_stage(1, "interview", 7)
    detail = ask("jobs/1")["application_detail"]
    assert (detail["state"], detail["open_reply"]) == ("interview", None)
    assert ask("overview")["attention"]["replies"] == 0
    history = [(event["kind"], event["detail"]) for event in ask("jobs/1")["history"]]
    assert history[:2] == [("answered", "received"), ("answered", "interview")], "by time"
    assert history[-1] == ("interview", None)


def test_an_answered_application_still_counts_as_submitted(add, agent: Store, ask) -> None:
    for stage in (None, "interview", "job_offer", "rejection"):
        job = add(status="offered")
        agent.save_draft(job, LETTER, "hash")
        agent.mark_applied(job, "sent")
        agent.set_stage(job, stage, 1)
    overview = ask("overview")
    assert overview["applied"] == 4
    states = ["applied", "interview", "job_offer", "rejection"]
    assert {state: overview["applications"][state] for state in states} == dict.fromkeys(states, 1)
    assert ask("applications", state=states)["total"] == 4
    assert ask("applications", group="submitted")["total"] == 4, "the list behind the number"
    assert ask("applications", state="rejection")["total"] == 1


def test_an_application_without_a_recorded_time_says_so(add, agent: Store, ask) -> None:
    add(status="offered")
    agent._db.execute("DELETE FROM events")
    agent._db.commit()
    assert ask("applications")["items"][0]["changed_at"] is None


# --- Overview ---


def test_the_overview_counts_stored_data(add, agent: Store, ask) -> None:
    add(95, status="offered")
    add(85)
    agent.skip_job(add(85, status="offered"))
    add(90, keep=False, status="rejected")
    add(88, status="offered")
    agent.save_draft(5, LETTER, "hash")
    agent.mark_applied(5, "sent")
    agent.add_search(5, 2, 1)
    overview = ask("overview")
    assert overview["first_name"] == "Alex"
    assert overview["discovered"]["total"] == 5
    assert overview["strong_matches"] == 2, "only listings that are still open"
    assert [job["id"] for job in overview["top_matches"]] == [1, 2]
    assert [job["id"] for job in overview["recent"]] == [5, 4, 3, 2, 1]
    assert overview["applied"] == 1
    assert {k: overview["last_search"][k] for k in ("found", "offered", "failed_sources")} == {
        "found": 5, "offered": 2, "failed_sources": 1,
    }  # fmt: skip
    assert {item["kind"] for item in overview["activity"]} == {
        "offered", "skipped", "drafted", "sent", "search",
    }  # fmt: skip


def test_a_daily_run_that_stopped_is_shown(agent: Store, ask) -> None:
    assert ask("overview")["overdue_since"] is None, "it has never run"
    today = NOW.astimezone(WARSAW).date()
    agent.set_meta("last_run", (today - timedelta(days=1)).isoformat())
    assert ask("overview")["overdue_since"] is None
    old = (today - timedelta(days=3)).isoformat()
    agent.set_meta("last_run", old)
    agent.add_search(3, 0, 0, started_at=NOW, origin="panel")
    assert ask("overview")["overdue_since"] == old, "a search by hand does not hide it"


def last_seen(agent: Store, job_id: int, *age: str) -> None:
    """`age` is one or more SQLite modifiers such as '-31 days'."""
    marks = ", ".join("?" * len(age))
    agent._db.execute(
        f"UPDATE jobs SET seen_at = datetime('now', {marks}) WHERE id = ?", (*age, job_id)
    )
    agent._db.commit()


def ids(items: list[dict]) -> list[int]:
    return [item["id"] for item in items]


def strong_matches(ask) -> list[int]:
    """What the page behind the number lists, after checking that the number says the same."""
    overview = ask("overview")
    page = ask("jobs", open_match=True, min_score=overview["strong_match_score"], page_size=100)
    assert overview["strong_matches"] == page["total"] == len(page["items"])
    return ids(page["items"])


@pytest.mark.parametrize(
    ("age", "is_open"),
    [
        (["-29 days"], True),
        (["-30 days", "+60 seconds"], True),
        (["-30 days", "-1 seconds"], False),
        (["-31 days"], False),
        (["-90 days"], False),
    ],
)
@pytest.mark.parametrize("status", ["new", "offered"])
def test_only_listings_seen_in_the_last_30_days_are_recommended(
    add, agent: Store, ask, status, age, is_open
) -> None:
    add(95, status=status)
    last_seen(agent, 1, *age)
    expected = [1] if is_open else []
    assert strong_matches(ask) == expected
    assert ids(ask("overview")["top_matches"]) == expected
    assert [job.id for job in agent.open_jobs()] == (expected if status == "new" else [])


def test_an_expired_listing_and_its_application_stay_visible(add, agent: Store, ask) -> None:
    add(95, status="offered")
    agent.save_draft(1, LETTER, "hash")
    last_seen(agent, 1, "-90 days")
    assert ids(ask("jobs")["items"]) == ids(ask("overview")["recent"]) == [1]
    assert ask("jobs/1")["application"] == "draft"
    assert ask("overview")["discovered"]["total"] == ask("overview")["attention"]["draft"] == 1
    assert ask("applications", state="draft")["total"] == 1


def test_a_listing_found_on_another_site_is_recommended_again(
    add, agent: Store, make_job, ask
) -> None:
    add(95, source="alerts", provider_id="alerts:1", title="Intern")
    found_at = ask("jobs/1")["found_at"]
    last_seen(agent, 1, "-31 days")
    assert strong_matches(ask) == []
    copy = make_job(source="adzuna", provider_id="adzuna:7", title="Intern", url="https://a.pl/7")
    assert not agent.add_job(copy)
    assert strong_matches(ask) == [1]
    job = ask("jobs/1")
    assert job["sources"] == ["adzuna", "alerts"]
    assert job["found_at"] == found_at


def test_a_copy_does_not_speak_for_the_companys_own_page(add, agent: Store, make_job, ask) -> None:
    add(95, source="greenhouse", provider_id="greenhouse:1", title="Intern")
    last_seen(agent, 1, "-31 days")
    copy = make_job(source="adzuna", provider_id="adzuna:7", title="Intern", url="https://a.pl/7")
    assert not agent.add_job(copy)
    assert strong_matches(ask) == [], "the company has not shown it for a month"
    assert ask("jobs/1")["sources"] == ["adzuna", "greenhouse"]


def test_the_number_of_strong_matches_is_the_number_behind_it(add, agent: Store, ask) -> None:
    add(95)
    add(80, status="offered")
    add(79)
    add(92, status="offered", title="Sending")
    agent.save_draft(4, LETTER, "hash")
    agent.link_draft_message(4, 7)
    assert agent.claim_draft(4, 7, "hash") == "claimed"
    add(94, keep=False)
    add(None)
    add(99, status="offered", title="Expired")
    last_seen(agent, 7, "-31 days")
    for status in ("rejected", "skipped", "applied"):
        add(98, status=status)
    assert strong_matches(ask) == [1, 2]
    assert ids(ask("overview")["top_matches"]) == ids(ask("jobs", open_match=True)["items"])
    assert ids(ask("jobs", open_match=True)["items"]) == [1, 2, 3]
    assert ask("jobs")["total"] == 10, "without the filter nothing is hidden"


def test_the_students_own_minimum_can_be_higher(home: Path, add, ask) -> None:
    add(95)
    add(85)
    path = home / "private" / "profile.yaml"
    path.write_text(
        yaml.safe_dump(yaml.safe_load(path.read_text("utf-8")) | {"min_score": 90}), "utf-8"
    )
    assert ask("overview")["strong_match_score"] == 90
    assert strong_matches(ask) == [1]


def test_open_matches_can_be_filtered_further(add, ask) -> None:
    add(95, location="Remote", is_remote=True, title="Data Intern")
    add(90, status="offered", title="Data Intern", company="Beta")
    add(85, title="Web Intern")
    assert ids(ask("jobs", open_match=True, q="data")["items"]) == [1, 2]
    assert ids(ask("jobs", open_match=True, workplace="remote")["items"]) == [1]
    assert ids(ask("jobs", open_match=True, status="offered", min_score=80)["items"]) == [2]
    second = ask("jobs", open_match=True, page_size=2, page=2)
    assert (second["total"], ids(second["items"])) == (3, [3])


def test_days_before_the_recording_are_left_out(add, agent: Store, ask) -> None:
    """Listings of an older version have only a last-seen time, which is not a discovery."""
    for _ in range(3):
        add()
    since = (NOW - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
    agent.set_meta(HISTORY_SINCE, since)
    agent._db.execute("DELETE FROM events WHERE job_id < 3")
    agent._db.execute("UPDATE events SET at = '2026-12-22 07:00:00'")
    agent._db.commit()
    found = ask("overview")["discovered"]
    assert found["total"] == 3
    assert found["last_7_days"] is None, "a part of the week was not recorded"
    assert found["per_day"] == [
        {"day": "2026-12-21", "count": 0}, {"day": "2026-12-22", "count": 1},
        {"day": "2026-12-23", "count": 0},
    ]  # fmt: skip


def test_discoveries_belong_to_the_day_in_warsaw(add, agent: Store, ask) -> None:
    add()
    agent._db.execute("UPDATE events SET at = '2026-12-21 23:30:00'")  # 00:30 on the 22nd
    agent._db.commit()
    per_day = ask("overview")["discovered"]["per_day"]
    assert per_day == [{"day": "2026-12-22", "count": 1}, {"day": "2026-12-23", "count": 0}]


# --- AI usage ---


def use(agent: Store, settings, moment: datetime, operation="assessment", tokens=None) -> None:
    budget = AiBudget(agent, settings, lambda: moment)
    model = settings.assess_model if operation == "assessment" else settings.letter_model
    call = budget.reserve(operation, model)
    budget.finish(call, "ok", [Attempt(model, tokens or Tokens(1000, 200, 50, 5))])


def test_usage_adds_up(agent: Store, make_settings, ask) -> None:
    ask.env = {"AI_MODE": "economy", "AI_PRICES": "claude-haiku-5-5:1/5"}
    settings = make_settings(**ask.env)
    tokens = Tokens(1000, 200)
    use(agent, settings, NOW, tokens=tokens)
    use(agent, settings, NOW, "letter", tokens)
    use(agent, settings, NOW - timedelta(days=2), tokens=tokens)
    agent.add_cache_hit("assessment", "m", (NOW - timedelta(minutes=1)).isoformat())
    usage = ask("usage", days=7)
    today, month = usage["today"], usage["month"]
    assert today["assessments"] == {"used": 1, "limit": 10, "remaining": 9}
    assert today["letters"] == {"used": 1, "limit": 3, "remaining": 2}
    assert month["assessments"] == {"used": 2, "limit": 200, "remaining": 198}
    assert (today["input_tokens"], today["output_tokens"], today["cache_hits"]) == (2000, 400, 1)
    assert today["cost"] == {"usd": pytest.approx(0.002), "calls_without_price": 1}
    assert [day["assessments"] for day in usage["history"]] == [0, 0, 0, 0, 1, 0, 1]
    assert usage["fallback"] == {
        "is_on": False, "assessments": None, "letters": None, "problem": None,
    }  # fmt: skip


def test_without_prices_there_is_no_cost(agent: Store, make_settings, ask) -> None:
    ask.env = {"AI_MODE": "economy"}
    use(agent, make_settings(**ask.env), NOW)
    usage = ask("usage")
    assert usage["has_prices"] is False
    assert usage["today"]["cost"] == {"usd": None, "calls_without_price": 1}


def test_a_used_up_limit_is_a_fallback(agent: Store, make_settings, ask) -> None:
    ask.env = {"AI_MODE": "economy", "AI_ASSESSMENTS_PER_DAY": 1, "AI_LETTERS_PER_DAY": 1,
               "AI_LETTERS_PER_MONTH": 1}  # fmt: skip
    settings = make_settings(**ask.env)
    use(agent, settings, NOW)
    use(agent, settings, NOW, "letter")
    AiBudget(agent, settings).set_problem("Claude API: SECRET of the provider", "credit")
    assert ask("overview")["ai"]["fallback"] == {
        "is_on": True, "assessments": "day", "letters": "month", "problem": "credit",
    }  # fmt: skip


def test_an_older_problem_has_no_known_kind(agent: Store, ask) -> None:
    ask.env = {"AI_MODE": "economy"}
    agent.set_meta("ai_problem", "written by an older version")
    assert ask("usage")["fallback"]["problem"] == "other"


def test_free_mode_is_not_a_fallback(ask) -> None:
    usage = ask("usage")
    assert (usage["mode"], usage["fallback"]) == ("free", None)
    assert usage["today"]["assessments"] == {"used": 0, "limit": 0, "remaining": 0}


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        (datetime(2026, 10, 24, 21, 59, tzinfo=UTC), "2026-10-24"),
        (datetime(2026, 10, 24, 22, 0, tzinfo=UTC), "2026-10-25"),
        # The clocks change on this day, so it has 25 hours.
        (datetime(2026, 10, 25, 22, 59, tzinfo=UTC), "2026-10-25"),
        (datetime(2026, 10, 25, 23, 0, tzinfo=UTC), "2026-10-26"),
    ],
)
def test_usage_days_start_at_midnight_in_warsaw(agent, make_settings, moment, day) -> None:
    settings = make_settings(AI_MODE="economy")
    use(agent, settings, moment)
    budget = AiBudget(agent, settings, lambda: datetime(2026, 10, 28, 12, tzinfo=UTC))
    used = {str(date): usage.assessments for date, usage in budget.daily_usage(7)}
    assert len(used) == 7
    assert [date for date, count in used.items() if count] == [day]


# --- Privacy ---

SECRETS = {
    "TELEGRAM_BOT_TOKEN": "SECRET-TELEGRAM", "TELEGRAM_CHAT_ID": "SECRET-CHAT",
    "GMAIL_ADDRESS": "SECRET-ADDRESS@example.com", "GMAIL_APP_PASSWORD": "SECRET-PASSWORD",
    "ADZUNA_APP_ID": "SECRET-ID", "ADZUNA_APP_KEY": "SECRET-KEY",
    "ANTHROPIC_API_KEY": "SECRET-CLAUDE", "AI_MODE": "economy",
    "CALENDAR_ICS_URL": "https://example.com/SECRET-FEED.ics",
}  # fmt: skip


def test_no_answer_contains_private_data(home: Path, add, agent: Store, profile, ask) -> None:
    path = home / "private" / "profile.yaml"
    secret = {
        "email": "SECRET-MAIL@example.com", "phone": "SECRET-PHONE", "about": "SECRET-ABOUT",
        "links": {"site": "https://SECRET-LINK"}, "home": {"lat": 52.18765, "lon": 21.18765},
        "campus": {"lat": 52.28765, "lon": 21.08765},
        "cv_path": "private/SECRET-CV.pdf", "weekly_busy": {},
    }  # fmt: skip
    path.write_text(yaml.safe_dump(profile.model_dump(mode="json") | secret), encoding="utf-8")
    (home / "private" / "SECRET-CV.pdf").write_bytes(b"SECRET-CONTENT")
    add(status="offered")
    agent.save_draft(1, LETTER, "SECRET-HASH")
    with agent._db:  # as an older version left it
        agent._db.execute("UPDATE drafts SET recipient = 'SECRET-RECIPIENT@example.com'")
    agent.save_answer("SECRET-CACHE", "SECRET-ANSWER")
    transit = home / "private" / "transit"
    transit.mkdir()
    write_table(table_path(transit, "home"), (52.18765, 21.18765), [(52.18765, 21.18765, 0)])
    ask.env = SECRETS
    signed_in(home / "private").token.write_text('{"refresh_token": "SECRET-REFRESH"}')
    for read in (*READS, "openapi.json"):
        text = str(ask(read))
        if read.startswith("cv"):  # The preview shows what the student wrote for companies.
            text = text.replace("SECRET-ABOUT", "", 1)
        assert "SECRET" not in text.upper().replace("SECRETS", ""), read
        assert "8765" not in text and str(home) not in text, read
    view = ask("settings")
    assert {item["name"]: item["state"] for item in view["integrations"]} == {
        "claude": "configured", "telegram": "configured", "gmail": "configured",
        "replies": "off", "job_alerts": "off", "adzuna": "configured",
        "calendar": "configured",
    }  # fmt: skip
    assert ask("profile")["has_cv"] is True


def test_gmail_is_connected_by_signing_in_and_not_by_a_setting(home: Path, ask) -> None:
    def gmail() -> tuple[str, bool]:
        view = ask("settings")
        states = {item["name"]: item["state"] for item in view["integrations"]}
        return states["gmail"], view["creates_gmail_drafts"]

    ask.env = {"SEND_EMAILS": "true", "GMAIL_ADDRESS": "x", "GMAIL_APP_PASSWORD": "x"}
    assert gmail() == ("not_configured", False)
    files = signed_in(home / "private")
    assert gmail() == ("configured", True)
    files.token.unlink()
    assert gmail() == ("incomplete", False)


def test_integrations_that_are_half_ready(ask) -> None:
    ask.env = {
        "TELEGRAM_BOT_TOKEN": "x", "READ_JOB_ALERTS": "true", "READ_REPLIES": "true",
        "AI_MODE": "quality",
    }  # fmt: skip
    states = {item["name"]: item["state"] for item in ask("settings")["integrations"]}
    assert states == {
        "claude": "unverified", "telegram": "incomplete",
        "gmail": "not_configured", "replies": "incomplete", "job_alerts": "incomplete",
        "adzuna": "not_configured", "calendar": "not_configured",
    }  # fmt: skip


def test_free_hours_come_from_the_agents_own_rules(ask) -> None:
    availability = ask("profile")["availability"]
    monday = availability["days"][0]
    assert monday == {
        "day": "mon", "busy": [{"start": "08:00", "end": "14:00", "label": ""}],
        "free_hours": 4.0, "counted_hours": 4.0,
    }  # fmt: skip
    assert (availability["days"][1]["free_hours"], availability["days"][1]["counted_hours"]) == (
        10, 8,
    )  # fmt: skip
    assert availability["weekly_hours"] == 4 + 4 * 8


def test_a_changed_profile_marks_what_was_judged_before(home: Path, add, profile, ask) -> None:
    current = load_profile(home / "private" / "profile.yaml")
    add(80, weekly_hours=20, reasons_for=["Python"], profile_key=current.judging_key())
    add(80, weekly_hours=20)
    assert ask("jobs/1")["profile_changed"] is False
    assert ask("jobs/2")["profile_changed"] is None, "judged by an older version"

    changed = profile.model_dump(mode="json") | {"weekly_busy": {"mon": ["08:00-18:00"]}}
    (home / "private" / "profile.yaml").write_text(yaml.safe_dump(changed), encoding="utf-8")
    job = ask("jobs/1")
    assert job["profile_changed"] is True
    assert job["reasons_for"] == ["Python"], "what was written then is not rewritten"
    assert job["requirements"][0]["text"]["en"] == "Needs 20 h a week, you have 32 h free"


# --- Calendar ---


def at(day: int, clock: str, month: int = 12) -> datetime:
    """In Warsaw. The clock of these tests shows Wednesday, 23 December 2026, 12:00 there."""
    hour, minute = map(int, clock.split(":"))
    year = 2026 if month > 6 else 2027
    return datetime(year, month, day, hour, minute, tzinfo=WARSAW).astimezone(UTC)


def event(title: str, day: int, start: str, end: str, **more) -> CalendarEvent:
    return CalendarEvent(title, at(day, start), at(day, end), **more)


@pytest.fixture
def invite(add, agent: Store):
    """An application with an interview, planned when a time is given."""

    def build(start: datetime | None = None, end: datetime | None = None, place: str = "") -> int:
        job = add(status="offered")
        agent.mark_applied(job, "manual")
        assert agent.set_stage(job, "interview", 0)
        if start and end:
            assert agent.plan_interview(job, start, end, place, NOW)
        return job

    return build


def test_the_week_shows_classes_events_and_interviews(agent: Store, invite, ask) -> None:
    agent.save_calendar("private", [
        event("Dentist", 28, "09:00", "10:00", place="ul. Biała 1"),
        event("Parade", 28, "00:00", "00:00", is_all_day=True, is_busy=False),
    ])  # fmt: skip
    job = invite(at(28, "13:00"), at(28, "14:30"), "https://meet.example.com/abc, room 2")
    week = ask("calendar", week="2026-12-31")
    assert (week["first_day"], week["last_day"], week["is_current"]) == (
        "2026-12-28", "2027-01-03", False,
    )  # fmt: skip
    assert (week["previous_week"], week["next_week"]) == ("2026-12-21", "2027-01-04")
    monday = week["days"][0]
    assert [
        (one["kind"], one["start"], one["end"], one["lane"], one["lanes"])
        for one in monday["entries"]
    ] == [
        ("class", "08:00", "14:00", 0, 2),
        ("event", "09:00", "10:00", 1, 2),
        ("interview", "13:00", "14:30", 1, 2),
    ]
    assert [(one["start"], one["end"]) for one in monday["free"]] == [("14:30", "18:00")]
    assert (monday["free_hours"], monday["is_past"], monday["is_today"]) == (3.5, False, False)
    planned = monday["entries"][2]
    assert (planned["job_id"], planned["link"]) == (job, "https://meet.example.com/abc")
    assert [one["start"] for one in planned["clashes"]] == ["08:00"]
    assert week["days"][5]["free"] == week["days"][6]["free"] == [], "nobody works at the weekend"
    assert week["free_hours"] == 3.5 + 4 * 10


def test_an_all_day_event_has_its_own_place(agent: Store, ask) -> None:
    holiday = CalendarEvent("Holiday", at(29, "00:00"), at(31, "00:00"), is_all_day=True)
    agent.save_calendar("private", [holiday])
    days = ask("calendar", week="2026-12-28")["days"]
    assert [one["all_day"] for one in days] == [[], ["Holiday"], ["Holiday"], [], [], [], []]
    assert all(one["entries"] == [] for one in days[1:])


def test_today_counts_only_what_is_left_of_it(ask) -> None:
    week = ask("calendar")
    assert (week["is_current"], week["now"]) == (True, 12 * 60)
    past, today = week["days"][1:3]
    assert (past["is_past"], past["free"], past["free_hours"]) == (True, [], 0)
    assert today["is_today"] is True
    assert [(one["start"], one["end"]) for one in today["free"]] == [("12:00", "18:00")]


def test_a_night_event_belongs_to_both_days(agent: Store, ask) -> None:
    party = CalendarEvent("Party", at(29, "22:00"), at(30, "02:00"))
    agent.save_calendar("private", [party, event("Alarm", 30, "23:55", "23:59")])
    week = ask("calendar", week="2026-12-28")
    evening, night, alarm = [*week["days"][1]["entries"], *week["days"][2]["entries"]]
    assert (evening["start"], evening["end"], evening["bottom"]) == ("22:00", "24:00", 24 * 60)
    assert (night["start"], night["end"], night["top"]) == ("00:00", "02:00", 0)
    assert alarm["bottom"] - alarm["top"] == 30, "still large enough to read"
    assert (week["from_hour"], week["to_hour"]) == (0, 24)


def test_an_event_until_midnight_ends_there(agent: Store, ask) -> None:
    agent.save_calendar("private", [CalendarEvent("Film", at(29, "21:00"), at(30, "00:00"))])
    week = ask("calendar", week="2026-12-28")
    assert week["days"][1]["entries"][0]["end"] == "24:00"
    assert week["days"][2]["entries"] == []


@pytest.mark.parametrize(
    ("day", "weekday"), [(date(2027, 3, 28), 6), (date(2026, 10, 25), 6)]
)  # the days with 23 and 25 hours
def test_the_clock_change_moves_nothing(agent: Store, ask, day: date, weekday: int) -> None:
    start = datetime(day.year, day.month, day.day, 10, tzinfo=WARSAW).astimezone(UTC)
    agent.save_calendar("private", [CalendarEvent("Run", start, start + timedelta(hours=1))])
    found = ask("calendar", week=str(day))["days"][weekday]["entries"][0]
    assert (found["start"], found["end"], found["top"]) == ("10:00", "11:00", 600)


def test_interviews_are_listed_until_they_are_over(agent: Store, invite, ask) -> None:
    later = invite(at(4, "09:00", month=1), at(4, "10:00", month=1), "ul. Prosta 5")
    now = invite(at(23, "11:30"), at(23, "12:30"))
    invite(at(23, "10:00"), at(23, "11:59"))
    open_one = invite()
    week = ask("calendar")
    assert [one["job_id"] for one in week["interviews"]] == [now, later]
    assert [one["job_id"] for one in week["without_time"]] == [open_one]
    assert ask("overview")["next_interview"]["job_id"] == now
    listed = ask(f"jobs/{later}")["interview"]
    assert (listed["day"], listed["start"], listed["place"], listed["link"]) == (
        "2027-01-04", "09:00", "ul. Prosta 5", None,
    )  # fmt: skip
    assert [one["title"] for one in listed["clashes"]] == [""], "the profile names no class"
    assert listed["google_link"].startswith("https://calendar.google.com/calendar/render?")
    assert ask(f"jobs/{open_one}")["interview"] is None


@pytest.mark.parametrize("place", ["javascript:alert(1)", "ftp://example.com/x", "Room 2"])
def test_a_place_becomes_a_link_only_when_it_is_a_web_address(invite, ask, place: str) -> None:
    invite(at(28, "15:00"), at(28, "16:00"), place)
    assert ask("calendar")["interviews"][0]["link"] is None


@pytest.mark.parametrize("week", ["2019-12-31", "2100-01-01", "monday", "2027-02-30"])
def test_a_week_that_does_not_exist(ask, week: str) -> None:
    assert ask("calendar", expect=422, week=week)["error"]["code"] == "invalid_request"


def test_the_calendar_needs_a_profile(home: Path, invite, ask) -> None:
    invite(at(28, "15:00"), at(28, "16:00"))
    (home / "private" / "profile.yaml").unlink()
    assert ask("calendar", expect=404)["error"]["code"] == "profile_missing"
    assert ask("overview")["next_interview"]["start"] == "15:00", "an interview is not lost"


def test_the_interviews_can_be_downloaded(agent: Store, invite, make_settings, tmp_path) -> None:
    invite(at(28, "15:00"), at(28, "16:00"), "ul. Prosta 5")
    invite(at(23, "09:00"), at(23, "10:00"))
    agent.save_calendar("private", [event("Dentist", 28, "09:00", "10:00")])
    app = create_app(make_settings(), static=tmp_path / "none", now=lambda: NOW)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        answer = client.get("/api/v1/calendar/interviews.ics")
    assert answer.headers["content-type"].startswith("text/calendar")
    assert "attachment" in answer.headers["content-disposition"]
    assert answer.text.count("BEGIN:VEVENT") == 1, "neither the past nor other calendars"
    assert "DTSTART:20261228T140000Z" in answer.text and "Dentist" not in answer.text


def test_imported_classes_count_in_the_usual_week(agent: Store, ask) -> None:
    classes = [
        CalendarEvent("Physics", start, start + timedelta(hours=6))
        for start in (at(22, "08:00") + timedelta(weeks=week) for week in range(4))
    ]
    before = ask("profile")["availability"]
    agent.save_calendar("timetable", classes)
    after = ask("profile")["availability"]
    assert (before["has_imported_classes"], after["has_imported_classes"]) == (False, True)
    assert after["days"][1]["busy"] == [{"start": "08:00", "end": "14:00", "label": "Physics"}]
    assert after["weekly_hours"] == before["weekly_hours"] - 4
    week = ask("calendar", week="2026-12-29")
    assert [one["kind"] for one in week["days"][1]["entries"]] == ["event"], "and only once"
    assert [(one["name"], one["events"]) for one in week["calendars"]] == [("timetable", 4)]


# --- What the agent's records say about a connection ---


def uses(ask) -> dict[str, dict | None]:
    return {item["name"]: item["last_use"] for item in ask("settings")["integrations"]}


READY = {
    "TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_CHAT_ID": "1", "GMAIL_ADDRESS": "x",
    "GMAIL_APP_PASSWORD": "x", "ADZUNA_APP_ID": "x", "ADZUNA_APP_KEY": "x",
    "READ_JOB_ALERTS": "true", "READ_REPLIES": "true", "AI_MODE": "economy",
    "ANTHROPIC_API_KEY": "x", "CALENDAR_ICS_URL": "https://example.com/feed.ics",
}  # fmt: skip


def test_a_filled_in_key_is_not_a_working_connection(home: Path, ask) -> None:
    ask.env = READY
    signed_in(home / "private")
    states = {item["state"] for item in ask("settings")["integrations"]}
    assert states == {"configured"}
    assert set(uses(ask).values()) == {None}


def test_the_daily_summary_shows_that_telegram_worked(add, agent: Store, ask) -> None:
    ask.env = READY
    agent.note_told([add()])
    assert uses(ask)["telegram"]["worked"] is True
    assert "notified" in {one["kind"] for one in ask("overview")["activity"]}


def test_recorded_work_shows_that_a_connection_worked(add, agent: Store, ask) -> None:
    ask.env = READY
    add(status="offered")
    call = agent.reserve_ai_call("assessment", "m", NOW.isoformat(), ("", ""), CallLimits(5, 5))
    agent.finish_ai_call(call, "ok")
    assert uses(ask)["telegram"]["worked"] is True
    assert uses(ask)["claude"] == {"worked": True, "at": "2026-12-23T11:00:00Z"}
    assert uses(ask)["gmail"] is uses(ask)["adzuna"] is None
    call = agent.reserve_ai_call("letter", "m", NOW.isoformat(), ("", ""), CallLimits(5, 5))
    assert uses(ask)["claude"]["worked"] is True, "a request without an answer yet says nothing"
    agent.finish_ai_call(call, "failed")
    assert uses(ask)["claude"]["worked"] is False


def test_the_settings_say_whether_the_inbox_could_be_read(agent: Store, ask) -> None:
    ask.env = READY
    agent.set_meta(REPLIES_READ_AT, "2026-12-22T10:00:00+00:00")
    assert uses(ask)["replies"] == {"worked": True, "at": "2026-12-22T10:00:00Z"}
    agent.set_meta(REPLIES_FAILED_AT, "2026-12-23T10:00:00+00:00")
    assert uses(ask)["replies"] == {"worked": False, "at": "2026-12-23T10:00:00Z"}


def test_the_settings_say_whether_the_linked_calendar_could_be_read(agent: Store, ask) -> None:
    ask.env = READY
    agent.save_calendar("timetable", [])
    assert uses(ask)["calendar"] is None, "a file is not the link"
    agent.save_calendar(LINKED_CALENDAR, [])
    assert uses(ask)["calendar"]["worked"] is True
    agent.set_meta(CALENDAR_FAILED_AT, "2099-01-01T10:00:00+00:00")
    assert uses(ask)["calendar"] == {"worked": False, "at": "2099-01-01T10:00:00Z"}


@pytest.mark.parametrize(
    ("problem", "worked"),
    [("login", False), ("connection", False), ("recipient", True), ("refused", True),
     ("file", None), ("not_in_sent", None), (None, None)],
)  # fmt: skip
def test_a_failed_draft_says_whether_gmail_answered(
    home: Path, add, agent: Store, ask, problem, worked
) -> None:
    ask.env = READY
    signed_in(home / "private")
    add(status="offered")
    agent.save_draft(1, LETTER, "hash")
    agent.set_draft_status(1, "failed", problem)
    use = uses(ask)["gmail"]
    assert (use and use["worked"]) is worked


# --- Only reading ---


def test_looking_changes_nothing(home: Path, add, agent: Store, ask) -> None:
    add(status="offered")
    path = home / "private" / "agent.db"
    ask.env = {"AI_MODE": "economy", "ANTHROPIC_API_KEY": "x"}
    before = path.read_bytes()
    for _ in range(2):
        for read in READS:
            ask(read)
    assert path.read_bytes() == before
    assert agent.ai_usage("").requests == 0
    assert sorted(file.name for file in path.parent.iterdir()) == ["agent.db", "profile.yaml"]


def test_sqlite_refuses_to_write(home: Path, add) -> None:
    add()
    store = ReadOnlyStore(home / "private" / "agent.db")
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        store.set_status(1, "applied")
    store.close()


def test_the_bot_can_work_at_the_same_time(home: Path, add, agent: Store, ask) -> None:
    add()
    agent._db.execute("BEGIN IMMEDIATE")
    agent._db.execute("UPDATE jobs SET status = 'offered'")
    assert ask("jobs/1")["status"] == "new", "not finished, so not visible"
    agent._db.commit()
    assert ask("jobs/1")["status"] == "offered"


def test_reading_and_writing_together_never_fails(home: Path, make_settings, make_job) -> None:
    path = home / "private" / "agent.db"
    Store(path).close()
    app = create_app(make_settings(), static=home, now=lambda: NOW)
    problems: list[object] = []

    def write(name: int) -> None:
        store = Store(path)
        try:
            for n in range(15):
                store.add_job(make_job(title=f"{name} {n}", url=f"https://example.com/{name}/{n}"))
        except Exception as error:
            problems.append(error)
        finally:
            store.close()

    def read() -> None:
        client = TestClient(app, base_url="http://127.0.0.1")
        for _ in range(15):
            answer = client.get("/api/v1/overview")
            body = answer.json()
            if answer.status_code != 200 or body["discovered"]["total"] % 1:
                problems.append(answer.text)

    threads = [threading.Thread(target=write, args=(n,)) for n in range(2)]
    threads += [threading.Thread(target=read) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert problems == []
    assert sum(Store(path).count_by_status().values()) == 30


def test_a_database_of_another_version_is_not_touched(home: Path, agent: Store, ask) -> None:
    agent._db.execute("PRAGMA user_version = 99")
    assert ask("jobs", expect=503)["error"]["code"] == "database_unavailable"
    assert ask("health")["status"] == "ok"


def test_a_damaged_database_is_explained(home: Path, ask) -> None:
    (home / "private" / "agent.db").write_bytes(b"not a database" * 100)
    body = ask("overview", expect=503)
    assert body["error"]["code"] == "database_unavailable"
    assert "agent.db" not in str(body)


# --- Commute ---

CENTRE, FAR = (52.2300, 21.0100), (52.1640, 21.0900)


def at_office(point: tuple[float, float], minutes: int, **changes) -> dict:
    return {
        "office": point, "commute_minutes": minutes, "commute_is_exact": True,
        "workplace": "office", "commute_points": 0,
    } | changes  # fmt: skip


def test_the_commute_page_without_data(home: Path, agent, ask) -> None:
    view = ask("commute")
    assert view["map"] is None and view["trips"] == [] and view["spots"] == []
    assert [(group["workplace"], group["jobs"]) for group in view["groups"]] == [
        ("remote", 0), ("hybrid", 0), ("office", 0),
    ]  # fmt: skip
    (home / "private" / "profile.yaml").unlink()
    assert ask("commute", expect=404)["error"]["code"] == "profile_missing"


def test_work_at_home_in_between_and_in_the_office(add, ask) -> None:
    add(90, workplace="remote")
    add(85, **at_office(CENTRE, 20, workplace="hybrid", office_days=2), weekly_hours=20)
    add(70, **at_office(CENTRE, 30), weekly_hours=16)
    add(82, **at_office(FAR, 50, commute_points=10), weekly_hours=40)
    add(75, commute_minutes=25)  # the centre stands in for an unknown address
    view = ask("commute")
    assert view["groups"] == [
        {"workplace": "remote", "jobs": 1, "strong_matches": 1, "minutes": None,
         "weekly_hours": None, "points": None},
        {"workplace": "hybrid", "jobs": 1, "strong_matches": 1, "minutes": 20,
         "weekly_hours": 1.3, "points": 0},
        {"workplace": "office", "jobs": 3, "strong_matches": 1, "minutes": 40,
         "weekly_hours": 5.2, "points": 5},
    ]  # fmt: skip
    assert view["without_address"] == 1
    assert [trip["commute"]["minutes"] for trip in view["trips"]] == [20, 30, 50]
    for group in view["groups"]:
        found = ask("jobs", open_match=True, workplace=group["workplace"])["total"]
        assert found == group["jobs"], "the link next to the number leads to these listings"


def test_only_listings_that_are_still_open_are_compared(add, ask) -> None:
    for changes in ({"status": "applied"}, {"status": "skipped"}, {"keep": False}):
        add(90, **changes, **at_office(CENTRE, 20))
    assert ask("commute")["trips"] == []


def test_offices_next_to_each_other_share_a_number(add, ask) -> None:
    next_door = (CENTRE[0] + 0.002, CENTRE[1])  # 220 metres
    outside = (52.08, 21.02)
    offices = ((FAR, 45), (CENTRE, 20), (next_door, 22), (outside, 60))
    for number, (point, minutes) in enumerate(offices):
        add(90 - number, **at_office(point, minutes))
    view = ask("commute")
    assert [trip["spot"] for trip in view["trips"]] == [1, 1, 2, None]
    assert [spot["number"] for spot in view["spots"]] == [1, 2]
    first, second = view["spots"]
    assert first["x"] < second["x"] and first["y"] < second["y"], "Wilanów is in the south-east"


def test_an_old_decision_finds_its_office_in_the_listing(add, ask) -> None:
    add(80, lat=CENTRE[0], lon=CENTRE[1], commute_minutes=20, commute_is_exact=True)
    add(79, commute_minutes=30, commute_is_exact=True)
    assert [trip["spot"] for trip in ask("commute")["trips"]] == [1, None]


def test_points_that_nobody_recorded_are_not_invented(add, ask) -> None:
    add(80, **at_office(CENTRE, 50, commute_points=None))
    view = ask("commute")
    assert view["groups"][2]["points"] is None and view["trips"][0]["commute"]["points"] is None
    add(80, **at_office(CENTRE, 50, commute_points=10))
    assert ask("commute")["groups"][2]["points"] == 10


def test_a_trip_from_a_university_that_changed(home: Path, add, ask) -> None:
    path = home / "private" / "profile.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["weekly_busy"] = {"tue": ["08:00-12:00 algorithms"]}
    campus = {"lat": 52.21, "lon": 21.01}

    def study_at(campus: dict | None) -> str:
        path.write_text(yaml.safe_dump(data | {"campus": campus}), encoding="utf-8")
        return load_profile(path).judging_key()

    trip = at_office(CENTRE, 20, campus_minutes=90) | {"profile_key": study_at(campus)}
    job = add(80, **trip, weekly_hours=20)
    view, from_campus = ask("commute"), ask(f"jobs/{job}")["requirements"][0]["text"]["en"]
    assert (view["outdated"], view["trips"][0]["commute"]["campus_minutes"]) == (0, 90)
    study_at(campus | {"lat": 52.3})
    assert ask("commute")["outdated"] == 1
    study_at(None)
    view = ask("commute")
    assert (view["outdated"], view["trips"][0]["commute"]["campus_minutes"]) == (1, None)
    from_home = ask(f"jobs/{job}")["requirements"][0]["text"]["en"]
    assert "leaves 36.5 of your 38" in from_campus
    assert "leaves 37.67 of your 38" in from_home, "the shorter trip"


def test_the_map_shows_the_best_stop_of_every_square(home: Path, agent, profile, ask) -> None:
    folder = home / "private" / "transit"
    folder.mkdir()
    stops = [(*CENTRE, 12), (CENTRE[0], CENTRE[1] + 0.0001, 31), (*FAR, 61), (52.5, 21.0, 5)]
    write_table(table_path(folder, "home"), profile.home.point, stops)
    city = ask("commute")["map"]
    squares = {band["up_to"]: band["squares"] for band in city["bands"]}
    assert {band: len(found) for band, found in squares.items()} == {
        20: 1, 30: 0, 45: 0, 60: 0, None: 1,
    }  # fmt: skip
    ((x, y),) = squares[20]
    assert 0 < x < city["width"] and 0 < y < city["height"]
    assert all(0 <= one["x"] < city["width"] for one in city["districts"])
    write_table(table_path(folder, "home"), (52.0, 21.0), stops)
    assert ask("commute")["map"] is None, "these are the times from another home"


def test_an_interview_at_the_office_says_when_to_leave(add, agent: Store, ask) -> None:
    job = add(80, **at_office(CENTRE, 25), office_address="ul. Prosta 20")
    agent.mark_applied(job, "manual")
    agent.set_stage(job, "interview", 1)
    start = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
    end = start + timedelta(hours=1)
    for place, answer in (("Prosta 20", (25, "10:25")), ("Google Meet", (None, None))):
        agent.plan_interview(job, start, end, place, NOW)
        planned = ask(f"jobs/{job}")["interview"]
        assert (planned["travel_minutes"], planned["leave_at"]) == answer


# --- Skills ---


def test_the_skills_page(add, ask) -> None:
    add(90, title="A", company="Quill", description="Python, Docker and React")
    add(80, title="B", description="Python and React. Docker is a plus.")
    add(70, title="C", description="SQL. Docker is a plus.")
    add(40, title="D", description="A nice office", keep=False)
    view = ask("skills")
    assert (view["jobs"], view["without_skills"], view["nothing_missing"]) == (4, 1, 1)
    assert view["wanted"] == [
        {"name": name, "kind": kind, "yours": yours, "jobs": len(needed + liked),
         "required_in": needed, "optional_in": liked}
        for name, kind, yours, needed, liked in [
            ("Docker", "infrastructure", None, [1], [2, 3]),
            ("Python", "language", "Python", [1, 2], []),
            ("React", "frontend", None, [1, 2], []),
            ("SQL", "database", "SQL", [3], []),
        ]
    ]  # fmt: skip
    assert view["listings"] == [
        {"job_id": 1, "title": "A", "company": "Quill"},
        {"job_id": 2, "title": "B", "company": "Acme"},
        {"job_id": 3, "title": "C", "company": "Acme"},
    ]
    assert view["not_asked_for"] == []


def test_each_step_counts_the_ones_before_as_learned(add, ask) -> None:
    add(90, title="A", description="Docker and React")
    add(80, title="B", description="React. Kubernetes")
    add(70, title="C", description="Tableau or Power BI. AWS is a plus")
    steps = ask("skills")["learn"]
    assert [
        (step["name"], step["missing_in"], step["optional_in"], step["completes"]) for step in steps
    ] == [
        ("Power BI", 1, 0, [3]),  # counts twice: nothing else is missing there
        ("React", 2, 0, []),
        ("Docker", 1, 0, [1]),  # only because React came first
        ("Kubernetes", 1, 0, [2]),
        ("AWS", 0, 1, []),
    ]
    assert steps[0]["alternatives"] == ["Tableau"], "and Tableau is no step of its own"
    assert steps[0]["project"] is None, "this profile has no project"


def test_a_step_says_what_helps(home: Path, add, ask) -> None:
    path = home / "private" / "profile.yaml"
    profile = yaml.safe_load(path.read_text(encoding="utf-8"))
    profile["projects"] = [{"name": "Trailmark", "description": "Plans hikes"}]
    path.write_text(yaml.safe_dump(profile), encoding="utf-8")
    add(80, title="Intern", description="FastAPI, PostgreSQL")
    fastapi, postgres = ask("skills")["learn"]
    assert (fastapi["name"], fastapi["builds_on"]) == ("FastAPI", ["Python"])
    assert (postgres["name"], postgres["builds_on"]) == ("PostgreSQL", ["SQL"])
    assert fastapi["project"] == "Trailmark"


def test_only_listings_that_a_skill_could_open_up(add, agent: Store, ask) -> None:
    """One more skill does not help where the language, the hours or the trip rule a job out."""
    add(80, description="Python")
    add(50, keep=False, description="React")  # only the score is too low
    add(80, keep=False, has_conflict=True, description="Java")
    add(80, status="skipped", description="Rust")
    add(None, description="Go and Scala")
    old = add(80, description="Kotlin")
    agent._db.execute("UPDATE jobs SET seen_at = '2020-01-01' WHERE id = ?", (old,))
    agent._db.commit()
    view = ask("skills")
    assert view["jobs"] == 2
    assert [skill["name"] for skill in view["wanted"]] == ["Python", "React"]


def test_a_framework_brings_its_language(home: Path, add, ask) -> None:
    path = home / "private" / "profile.yaml"
    profile = yaml.safe_load(path.read_text(encoding="utf-8"))
    path.write_text(yaml.safe_dump(profile | {"skills": ["Excel"]}), encoding="utf-8")
    add(80, title="Intern", description="Python and FastAPI")
    [step] = ask("skills")["learn"]
    assert (step["name"], step["completes"]) == ("FastAPI", [1])


def test_every_possible_listing_counts(monkeypatch, add, ask) -> None:
    """Regression: only the 500 best were counted, and nothing said so."""
    monkeypatch.setattr("internship_agent.dashboard.queries._MOST_OPEN", 2)
    for _ in range(3):
        add(80, description="Python")
    assert ask("skills")["jobs"] == 3


def test_the_skills_page_without_data(home: Path, agent, ask) -> None:
    view = ask("skills")
    assert (view["jobs"], view["wanted"], view["learn"]) == (0, [], [])
    assert view["not_asked_for"] == ["Python", "SQL"]
    (home / "private" / "profile.yaml").unlink()
    assert ask("skills", expect=404)["error"]["code"] == "profile_missing"


# --- The CV ---

DETAILS = """
title: Backend student
experience: [{role: Tutor, organisation: School, points: [Taught SQL]}]
projects: [{name: Bot, description: a chat bot, url: https://github.com/a/bot, skills: [Docker]}]
"""


def versions(home: Path, agent: Store) -> CvFiles:
    return CvFiles(agent, home / "private" / "cv.pdf", home / "private" / "cv")


def build(home: Path, agent: Store, profile, job_id: int | None):
    stored = agent.job(job_id) if job_id else None
    details = load_details(home / "private" / "cv.yaml")
    plan = plan_cv(profile, details, stored.job if stored else None)
    return versions(home, agent).build(plan, stored, NOW)


def test_the_cv_before_anything_was_made(ask) -> None:
    view = ask("cv")
    assert view["preview"]["title"] == "CS student"
    assert view["preview"]["pages"] == 1
    assert view["file"] == {
        "version": None, "is_for_listing": False, "exists": False, "is_up_to_date": None,
        "checks": [],
    }  # fmt: skip
    assert (view["has_details"], view["advice"], view["versions"]) == (False, None, [])


def test_the_cv_for_a_listing(home: Path, add, agent: Store, profile, ask) -> None:
    (home / "private" / "cv.yaml").write_text(DETAILS, encoding="utf-8")
    add(90, "offered", title="Intern", company="Quill", description="You know SQL and Docker.")
    add(80, title="Other")
    built = build(home, agent, profile, 1)
    view = ask("cv", listing=1)
    here = {"job_id": 1, "title": "Intern", "company": "Quill"}
    assert view["listing"] == here
    assert view["preview"]["skills"] == ["SQL", "Python"]
    assert view["preview"]["projects"][0]["address"] == "github.com/a/bot"
    assert view["file"]["version"] == built.version.id
    assert view["file"]["is_for_listing"] and view["file"]["is_up_to_date"]
    assert [(one["options"], one["kind"], one["where"]) for one in view["advice"]] == [
        (["SQL"], "shown", ["Tutor"]), (["Docker"], "not_listed", ["Bot"]),
    ]  # fmt: skip
    assert [one["job_id"] for one in view["listings"]] == [1, 2]
    (version,) = view["versions"]
    assert (version["listing"], version["is_in_use"], version["exists"]) == (here, False, True)

    (home / "private" / "cv.yaml").write_text("title: Changed", encoding="utf-8")
    assert ask("cv", listing=1)["file"]["is_up_to_date"] is False
    assert ask("cv")["file"]["version"] is None, "it was made for the other listing only"


def test_which_cv_a_company_got(home: Path, add, agent: Store, profile, ask) -> None:
    add(90, "offered", title="First")
    add(80, "offered", title="Second")
    built = build(home, agent, profile, None)
    agent.set_meta(CV_IN_USE, str(built.version.id))
    for job_id in (1, 2):
        agent.save_draft(job_id, LETTER, "hash")
        agent.link_draft_message(job_id, job_id)
    assert agent.claim_draft(1, 1, "hash", "mail", built.version.id) == "claimed"
    agent.mark_applied(1, "sent")
    view = ask("cv")
    (version,) = view["versions"]
    assert version["is_in_use"]
    assert [one["title"] for one in version["sent_to"]] == ["First"]
    letters = {
        one["listing"]["title"]: (one["state"], one["cv_version"]) for one in view["letters"]
    }
    assert letters == {"First": ("applied", 1), "Second": ("draft", None)}
    assert ask("jobs/1")["application_detail"]["cv_version"] == 1
    assert ask("jobs/2")["application_detail"]["cv_version"] is None

    path = versions(home, agent).path_of(built.version)
    assert (view["file"]["exists"], view["file"]["is_up_to_date"]) == (True, True)
    for size in (100, 0, None):
        path.unlink() if size is None else path.write_bytes(path.read_bytes()[:size])
        view = ask("cv")
        assert (view["versions"][0]["exists"], view["file"]["exists"]) == (False, False)
        assert view["file"]["is_up_to_date"] is None, "a damaged file is not the newest version"


def test_a_listing_names_the_cv_that_a_draft_would_get(
    home: Path, add, agent: Store, profile, ask
) -> None:
    for title in ("First", "Second"):
        add(90, "offered", title=title)
    own = {"version": None, "is_for_listing": False}
    assert [ask(f"jobs/{n}")["chosen_cv"] for n in (1, 2)] == [own, own]
    built = build(home, agent, profile, 1)
    special = {"version": built.version.id, "is_for_listing": True}
    assert [ask(f"jobs/{n}")["chosen_cv"] for n in (1, 2)] == [special, own]
    (home / "private" / "profile.yaml").unlink()
    assert ask("jobs/1")["chosen_cv"] is None


def test_an_empty_file_of_the_student_cannot_be_sent(home: Path, ask) -> None:
    (home / "private" / "cv.pdf").write_bytes(b"")
    file = ask("cv")["file"]
    assert (file["version"], file["exists"], file["checks"]) == (None, False, [])


def test_the_cv_page_tells_no_contact_detail(home: Path, add, agent, profile, ask) -> None:
    links = {"links": {"linkedin": "https://linkedin.com/in/SECRET-LINK"}}
    private = profile.model_copy(update=links)
    (home / "private" / "profile.yaml").write_text(
        yaml.safe_dump(private.model_dump(mode="json", exclude={"weekly_busy"})), "utf-8"
    )
    add(90, "offered")
    agent.save_draft(1, LETTER, "hash")
    build(home, agent, private, 1)
    view = ask("cv", listing=1)
    assert view["preview"]["contact"] == ["email", "phone", "linkedin"]
    assert {one["name"]: one["state"] for one in view["file"]["checks"]}["contact"] == "good"
    text = str(view)
    for secret in ("SECRET", profile.email, profile.phone, str(home)):
        assert secret not in text


def test_problems_of_the_cv_page_are_explained(home: Path, ask) -> None:
    assert ask("cv", expect=404, listing=7)["error"]["code"] == "job_not_found"
    (home / "private" / "cv.yaml").write_text("title: [SECRET]", encoding="utf-8")
    problem = ask("cv", expect=503)["error"]
    assert problem["code"] == "cv_details_invalid"
    assert "SECRET" not in str(problem)
    (home / "private" / "profile.yaml").unlink()
    assert ask("cv", expect=404)["error"]["code"] == "profile_missing"


def test_the_pages_and_the_decision_use_the_same_hours(
    home: Path, add, ask, make_job, make_assessment
) -> None:
    """Classes until 09:00, work from 09:00, and half an hour from there to the office."""
    path = home / "private" / "profile.yaml"
    values = yaml.safe_load(path.read_text(encoding="utf-8"))
    days = {day: ["08:00-09:00 class", "13:45-17:00 lab"] for day in ("mon", "tue")}
    values |= {"work_start": "09:00", "work_end": "17:00", "weekly_busy": days}
    path.write_text(yaml.safe_dump(values), encoding="utf-8")
    needed = {"weekly_hours": 33}
    job = add(80, **needed, commute_minutes=30, commute_is_exact=True)
    remote = add(80, **needed, workplace="remote")
    near, at_home = (ask(f"jobs/{one}")["requirements"][0] for one in (job, remote))
    assert "leaves only 24 of your 33.5 free hours" in near["text"]["en"]
    assert (near["state"], at_home["state"]) == ("unmet", "met")
    assert ask("profile")["availability"]["weekly_hours"] == 33.5

    class HalfAnHour:
        def minutes_to(self, target, from_campus: bool = False) -> int:
            return 30

    listing = make_job(lat=52.18, lon=21.0)
    decision = decide(
        listing, make_assessment(**needed), load_profile(path), HalfAnHour(), lambda _: None
    )
    assert not decision.keep
    assert "leaves only 24 of your 33.5 free hours" in decision.cons[0]
