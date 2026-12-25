from datetime import UTC, date, datetime

import pytest

from internship_agent.deadline import closing_day


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("Application deadline: 31 January 2027", (2027, 1, 31)),
        ("Deadline: January 5th, 2027", (2027, 1, 5)),
        ("Please apply by 2027-02-15.", (2027, 2, 15)),
        ("Applications close on 1 March 2027", (2027, 3, 1)),
        ("Send us your CV before the end of the day on 3 April 2027", (2027, 4, 3)),
        ("Applications are accepted until 30.06.2027", (2027, 6, 30)),
        ("Termin składania aplikacji: 15 stycznia 2027", (2027, 1, 15)),
        ("Aplikuj do 20.01.2027!", (2027, 1, 20)),
        ("Na zgłoszenia czekamy do dnia 5 lutego 2027 r.", (2027, 2, 5)),
        ("CV prosimy przesyłać do 10 marca 2027", (2027, 3, 10)),
    ],
)
def test_the_last_day_to_apply(make_job, text: str, day: tuple[int, int, int]) -> None:
    job = make_job(description=f"We build tools.\n{text}\nSee you.")
    assert closing_day(job) == date(*day)


@pytest.mark.parametrize(
    "text",
    [
        "The internship starts on 1 July 2027",
        "The position ends on 30 September 2027",
        "You will submit reports before 5 May 2027",
        "Apply by 31 January",
        "Apply by 03/04/2027",
        "Apply by 31 February 2027",
        "Umowa do 30.09.2027",
        "Founded on 12.05.2004. Apply now!",
    ],
)
def test_other_dates_are_no_deadline(make_job, text: str) -> None:
    assert closing_day(make_job(description=text)) is None


def test_the_date_of_the_source_counts_first(make_job) -> None:
    job = make_job(
        description="Apply by 1 May 2027", closes_at=datetime(2027, 4, 2, 23, tzinfo=UTC)
    )
    assert closing_day(job) == date(2027, 4, 2)
