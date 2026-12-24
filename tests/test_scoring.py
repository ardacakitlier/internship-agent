from datetime import UTC, datetime, time

import pytest

from internship_agent.agenda import Interview, leave_home
from internship_agent.eligibility import Trip, week_fit
from internship_agent.models import Decision
from internship_agent.profile import WEEKDAYS, BusyBlock, Place
from internship_agent.scoring import decide, minutes_to
from internship_agent.store import StoredJob
from internship_agent.transit import CITY_CENTRE

OFFICE = (52.18, 21.0)


class Commute:
    def __init__(self, minutes: int | None) -> None:
        self.minutes = minutes
        self.asked: list = []

    def minutes_to(self, target):
        self.asked.append(target)
        return self.minutes


def run(job, assessment, profile, minutes=20, office=None):
    return decide(job, assessment, profile, Commute(minutes), lambda _: office)


def test_good_match_is_kept(make_job, make_assessment, profile) -> None:
    decision = run(make_job(), make_assessment(weekly_hours=20), profile)
    assert decision.keep
    assert decision.score == 80
    assert any("28 h free" not in p and "20 h a week" in p for p in decision.pros)


@pytest.mark.parametrize(
    ("facts", "reason"),
    [
        ({"is_internship": False}, "Not an internship"),
        ({"skill_match": 40}, "Low technical match"),
        ({"weekly_hours": 30}, "30 h a week"),
        ({"weekly_hours": 40, "runs_during_term": True}, "40 h a week"),
        ({"required_languages": [{"code": "pl", "level": "C1"}]}, "Polish C1, you have A2"),
        (
            {"required_languages": [{"code": "de", "level": "B1"}]},
            "German B1, which is not in your profile",
        ),
    ],
)
def test_blockers(make_job, make_assessment, profile, facts, reason) -> None:
    decision = run(make_job(), make_assessment(**facts), profile)
    assert not decision.keep
    assert any(reason in con for con in decision.cons)


def test_language_the_student_speaks_is_fine(make_job, make_assessment, profile) -> None:
    needs = [{"code": "en", "level": "B2"}, {"code": "pl", "level": "A2"}]
    assert run(make_job(), make_assessment(required_languages=needs), profile).keep


def test_full_time_in_the_summer_does_not_clash(make_job, make_assessment, profile) -> None:
    facts = make_assessment(weekly_hours=40, runs_during_term=False)
    assert run(make_job(), facts, profile).keep


def test_far_office_is_dropped(make_job, make_assessment, profile) -> None:
    facts = make_assessment(office_address="ul. Daleka 1")
    decision = run(make_job(), facts, profile, minutes=50, office=OFFICE)
    assert not decision.keep
    assert decision.commute_is_exact


def test_unknown_office_shows_the_centre_but_never_drops(
    make_job, make_assessment, profile
) -> None:
    commute = Commute(90)
    decision = decide(make_job(), make_assessment(), profile, commute, lambda _: None)
    assert commute.asked == [CITY_CENTRE]
    assert decision.keep
    assert decision.score == 80
    assert not decision.commute_is_exact


def test_estimated_commute_warns_but_never_rejects(make_job, make_assessment, profile) -> None:
    """28 hours are free without travel, and 24 with 90 minutes each way."""
    facts = make_assessment(weekly_hours=28)
    decision = run(make_job(), facts, profile, minutes=90)
    assert decision.keep
    assert decision.score == 80
    assert (decision.commute_minutes, decision.commute_is_exact) == (90, False)
    assert not any("28 h" in pro for pro in decision.pros), "it is not presented as a sure fit"
    (warning,) = decision.cons
    assert "address is unknown" in warning
    assert "28 h if it is close, 24 h" in warning


def test_hours_that_never_fit_reject_without_an_address(make_job, make_assessment, profile) -> None:
    decision = run(make_job(), make_assessment(weekly_hours=29), profile, minutes=90)
    assert not decision.keep
    assert decision.cons == ["Needs 29 h a week, your classes leave 28 h"]


def test_a_known_office_still_counts_travel(make_job, make_assessment, profile) -> None:
    job = make_job(lat=OFFICE[0], lon=OFFICE[1])
    decision = run(job, make_assessment(weekly_hours=28), profile, minutes=40)
    assert not decision.keep
    assert decision.cons == ["Needs 28 h a week. The commute leaves only 24 of your 28 free hours"]


def test_the_trip_is_named_when_it_costs_hours(make_job, make_assessment, profile) -> None:
    """The profile page shows 28 free hours, so a bare 24 would look like a mistake."""
    job = make_job(lat=OFFICE[0], lon=OFFICE[1])
    near = run(job, make_assessment(weekly_hours=20), profile, minutes=0)
    far = run(job, make_assessment(weekly_hours=20), profile, minutes=30)
    assert near.pros == ["Needs 20 h a week, you have 28 h free"]
    assert far.pros == ["Needs 20 h a week. The commute leaves 24 of your 28 free hours"]


def test_a_decision_remembers_which_profile_it_was_made_for(
    make_job, make_assessment, profile
) -> None:
    before = run(make_job(), make_assessment(), profile).profile_key
    assert before == run(make_job(title="Other"), make_assessment(), profile).profile_key
    renamed = profile.model_copy(update={"phone": "+48 111", "message_language": "tr"})
    assert run(make_job(), make_assessment(), renamed).profile_key == before
    for change in ({"weekly_busy": {}}, {"max_commute_minutes": 20}, {"skills": ["Go"]}):
        changed = profile.model_copy(update=change)
        assert run(make_job(), make_assessment(), changed).profile_key != before


def test_long_commute_costs_points(make_job, make_assessment, profile) -> None:
    decision = run(make_job(lat=OFFICE[0], lon=OFFICE[1]), make_assessment(), profile, minutes=44)
    assert decision.score == 73


def test_remote_needs_no_commute(make_job, make_assessment, profile) -> None:
    decision = run(make_job(is_remote=True), make_assessment(), profile, minutes=999)
    assert decision.keep
    assert decision.commute_minutes is None


def test_match_from_the_model_is_limited_to_100(make_job, make_assessment, profile) -> None:
    assert run(make_job(), make_assessment(skill_match=900), profile).score == 100


# --- Hybrid work and the university ---


class FromBoth:
    """20 minutes from home, and what the test says from the university."""

    def __init__(self, campus: int) -> None:
        self.campus = campus

    def minutes_to(self, target, from_campus=False):
        return self.campus if from_campus else 20


@pytest.mark.parametrize(
    ("text", "points"),
    [
        ("In the office", 7),
        ("Hybrid work", 7),
        ("Hybrid work, 2 days a week in the office", 3),
        ("Hybrid work, 1 day a week in the office", 1),
    ],
)
def test_a_long_trip_costs_less_when_it_is_rare(
    make_job, make_assessment, profile, text, points
) -> None:
    job = make_job(lat=OFFICE[0], lon=OFFICE[1], description=text)
    decision = run(job, make_assessment(), profile, minutes=44)
    assert (decision.commute_points, decision.score) == (points, 80 - points)
    assert decision.office == OFFICE


def test_a_trip_to_the_centre_costs_no_points(make_job, make_assessment, profile) -> None:
    decision = run(make_job(), make_assessment(), profile, minutes=60)
    assert (decision.commute_points, decision.office) == (0, None)


def test_after_classes_the_trip_starts_at_the_university(
    make_job, make_assessment, profile
) -> None:
    """Classes on Monday end at 14:00. Four hours are left, if the office is next door."""
    job = make_job(lat=OFFICE[0], lon=OFFICE[1])
    facts = make_assessment(weekly_hours=28)
    assert not run(job, facts, profile, minutes=20).keep
    student = profile.model_copy(update={"campus": Place(lat=52.25, lon=20.99)})
    near = decide(job, facts, student, FromBoth(campus=0), lambda _: None)
    assert near.keep
    assert (near.commute_minutes, near.campus_minutes) == (20, 0)
    far = decide(job, facts, student, FromBoth(campus=60), lambda _: None)
    assert not far.keep
    assert far.score == near.score, "the score is about the usual trip, from home"


def test_hybrid_work_leaves_more_of_the_week(make_job, make_assessment, profile) -> None:
    where = {"lat": OFFICE[0], "lon": OFFICE[1]}
    facts = make_assessment(weekly_hours=28)
    assert not run(make_job(**where), facts, profile, minutes=40).keep
    hybrid = make_job(**where, description="Hybrid work, 3 days a week in the office")
    decision = run(hybrid, facts, profile, minutes=40)
    assert decision.keep, "the office days are those without classes"
    assert (decision.workplace, decision.office_days) == ("hybrid", 3)


def test_the_university_belongs_to_the_judgement(profile) -> None:
    student = profile.model_copy(update={"campus": Place(lat=52.25, lon=20.99)})
    assert student.judging_key() != profile.judging_key()


def test_the_way_to_an_interview(make_job, make_assessment) -> None:
    start = datetime(2027, 1, 13, 9, 0, tzinfo=UTC)
    decision = Decision(keep=True, score=80, commute_minutes=25, commute_is_exact=True)
    facts = make_assessment(office_address="ul. Prosta 20, Warszawa")
    stored = StoredJob(1, make_job(), "applied", facts, decision)

    def minutes(place: str, job: StoredJob = stored) -> int | None:
        return minutes_to(Interview(1, 1, "Intern", "Acme", start, start, place), job)

    assert minutes("Prosta 20, 4th floor") == 25
    assert minutes("https://meet.example.com/x") is None
    assert minutes("ul. Złota 59") is None, "another office of the company"
    vague = Decision(keep=True, score=80, commute_minutes=25)
    assert minutes("Prosta 20", StoredJob(1, make_job(), "applied", facts, vague)) is None
    leave = leave_home(Interview(1, 1, "Intern", "Acme", start, start, ""), 25)
    assert f"{leave:%H:%M}" == "09:25", "in Warsaw, with ten minutes to spare"


# --- To the minute ---


def with_classes(profile, block: str, **days: str):
    """From 09:00 to 17:00, with the same class on every day that has no other one."""
    blocks = {day: [BusyBlock.parse(days.get(day, block))] for day in WEEKDAYS}
    hours = {"work_start": time(9), "work_end": time(17), "weekly_busy": blocks}
    return profile.model_copy(update=hours)


@pytest.mark.parametrize(
    ("last", "free", "fits"),
    [("13:45-17:00 x", 23.75, "no"), ("14:00-17:00 x", 24, "yes"), ("14:15-17:00 x", 24.25, "yes")],
)
def test_a_quarter_of_an_hour_decides(
    make_job, make_assessment, profile, last: str, free: float, fits: str
) -> None:
    """Four days with 4.75 hours, and one that makes the difference."""
    student = with_classes(profile, "13:45-17:00 x", fri=last)
    week = week_fit(student, 24, Trip())
    assert (week.fits, week.free, week.total) == (fits, free, free)
    decision = run(make_job(is_remote=True), make_assessment(weekly_hours=24), student)
    assert decision.keep == (fits == "yes")
    said = " ".join(decision.pros + decision.cons)
    assert f"{free:g} h" in said, "the text and the decision give the same number"


def test_a_quarter_of_an_hour_that_is_missing_every_week(profile) -> None:
    student = with_classes(profile, "13:45-17:00 classes")
    week = week_fit(student, 24, Trip())
    assert (week.fits, week.free) == ("no", 23.75)
    assert week_fit(student, 23, Trip()).fits == "yes"


def test_one_minute_is_not_rounded_away(make_job, make_assessment, profile) -> None:
    """Fractions of an hour would add up to a little more or less than 24."""
    exact = with_classes(profile, "13:48-17:00 x")  # 4 h 48 min on five days
    assert week_fit(exact, 24, Trip()).fits == "yes"
    less = with_classes(profile, "13:48-17:00 x", fri="13:47-17:00 x")
    decision = run(make_job(is_remote=True), make_assessment(weekly_hours=24), less)
    assert not decision.keep
    assert decision.cons == ["Needs 24 h a week, your classes leave 23.98 h"]
    turkish = less.model_copy(update={"message_language": "tr"})
    (said,) = run(make_job(is_remote=True), make_assessment(weekly_hours=24), turkish).cons
    assert "23,98 saat" in said


def test_an_unknown_office_is_still_a_maybe(make_job, make_assessment, profile) -> None:
    student = with_classes(profile, "08:00-09:00 x")
    facts = make_assessment(weekly_hours=38, runs_during_term=True)
    guessed = run(make_job(), facts, student, minutes=30)
    assert guessed.keep
    assert "40 h if it is close, 37.5 h" in guessed.cons[0]
    known = run(make_job(lat=OFFICE[0], lon=OFFICE[1]), facts, student, minutes=30)
    assert known.cons == ["Needs 38 h a week. The commute leaves only 37.5 of your 40 free hours"]
    too_much = make_assessment(weekly_hours=41, runs_during_term=True)
    assert run(make_job(), too_much, student, minutes=30).keep is False
