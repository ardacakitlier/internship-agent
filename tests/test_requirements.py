"""What the fixed rules read in a listing. All sentences are made up."""

import time

import pytest

from internship_agent.assistant import office_address
from internship_agent.requirements import DateRange, Dates, StudyYears, read


@pytest.fixture
def stated(make_job):
    return lambda text, title="Software Intern": read(make_job(title=title, description=text))


def value(found):
    return None if found is None else found.value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Paid, full-time internship in a small team", "full"),
        ("Working arrangement: Full-time", "full"),
        ("You work from the office full time", "full"),
        ("Praca na pełny etat", "full"),
        ("Staż w pełnym wymiarze godzin", "full"),
        ("Part-time internship", "part"),
        ("Praca w niepełnym wymiarze godzin", "part"),
        ("Możliwość pracy na część etatu", "part"),
        ("Part-time or full-time", "either"),
        ("Full/part-time internship", "either"),
        ("Full-time internship, with a career afterwards (full-time or part-time)", "full"),
        # Not about this internship
        ("Be considered for future full-time roles", None),
        ("We prepare you for a full-time engineering career", None),
        ("A full-time offer may follow", None),
        ("Learn how a full-time software developer works", None),
        ("You are a full-time student", None),
        ("Enrolled in a university program full-time", None),
        ("Możliwość zatrudnienia na pełny etat", None),
        ("Full-stack team with a full calendar", None),
        ("Full-time availability would be a plus", None),
    ],
)
def test_working_time(stated, text, expected):
    assert value(stated(text).working_time) == expected


@pytest.mark.parametrize(
    ("text", "hours"),
    [
        ("Available for at least 30 hours per week", 30),
        ("Available 30-35 hours per week", 30),
        ("Minimum 30 godzin tygodniowo", 30),
        ("Co najmniej 25 godzin w tygodniu", 25),
        ("Jesteś dostępny/a min. 30 h w tygodniu", 30),
        ("Od 20 do 40 godz. tygodniowo", 20),
        ("Praca na 1/2 etatu", 20),
        ("Wymiar: 3/4 etatu lub pełny etat", 30),
        ("Pół etatu", 20),
        ("0,8 etatu", 32),
        ("Up to 40 hours a week", None),
        ("Support 24/7, 40 people in the team", None),
        ("Etat", None),
    ],
)
def test_the_fewest_hours(stated, text, hours):
    assert value(stated(text).weekly_hours) == hours


@pytest.mark.parametrize(
    ("text", "is_flexible"),
    [
        ("Flexible working hours", True),
        ("Flexible scheduling, so that you can combine it with your studies", True),
        ("Elastyczne godziny pracy", True),
        ("Elastyczny grafik dopasowany do zajęć", True),
        ("Możliwość łączenia stażu ze studiami", True),
        ("You are flexible and like to learn", False),
        ("Flexible benefits", False),
    ],
)
def test_flexible_hours(stated, text, is_flexible):
    assert bool(stated(text).flexible_hours) is is_flexible


@pytest.mark.parametrize(
    ("text", "months"),
    [
        ("Duration: Minimum 4 months (recommended 6 months, up to 12 months)", 4),
        ("Duration: 4+ months recommended", None),
        ("Duration: 3–6 months", 3),
        ("Staż trwa trzy miesiące", 3),
        ("Umowa zlecenie (min. 6 miesięcy)", 6),
        ("A contract for at least six months", 6),
        ("A 13-week program", 3),
        ("Internship: up to 6 months", None),
        ("5 paid days off after 6 months of the internship", None),
        ("At least 6 months of experience", None),
        ("Minimum 6 miesięcy doświadczenia", None),
        ("Paid every month", None),
    ],
)
def test_the_shortest_stay(stated, text, months):
    assert value(stated(text).months) == months


@pytest.mark.parametrize(
    ("text", "season"),
    [
        ("Join our summer internship", "summer"),
        ("Start date: Summer 2027", "summer"),
        ("Praktyki wakacyjne w dziale IT", "summer"),
        ("The internship runs from July to September", "summer"),
        ("Staż od lipca do września", "summer"),
        ("Summer internship of 12 weeks", "summer"),
        ("The internship runs from October to June", "term"),
        ("Also during the academic year", "term"),
        ("30 godzin, również w trakcie roku akademickiego", "term"),
        ("Contract: at least 6 months", "term"),
        # Six months are no summer internship, whatever the name says.
        ("Summer internship. Duration: at least 6 months", "term"),
        # Longer than the break, but not by much.
        ("Summer internship. Duration: at least 4 months", None),
        ("Duration: at least 4 months", None),
        ("Duration: at least 3 months", None),
        ("Our summer party is famous", None),
        ("Experience from a previous summer internship", None),
        ("Apply by summer 2027", None),
        ("Graduation in summer 2028", None),
        ("Nothing about time", None),
    ],
)
def test_summer_or_term(stated, text, season):
    assert stated(text).season == season


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("Currently pursuing a Bachelor's degree", "student"),
        ("Must be actively enrolled in a university program", "student"),
        ("Jesteś studentem/tką informatyki", "student"),
        ("Status studenta", "student"),
        ("Studiujesz informatykę lub pokrewny kierunek", "student"),
        ("Bachelor's degree in Computer Science. Students are welcome", "student"),
        ("Currently pursuing or recently completed a Bachelor's degree", "either"),
        ("For students and recent graduates", "either"),
        ("Studenci lub absolwenci informatyki", "either"),
        ("Must have already graduated", "graduate"),
        ("You have a completed Master's degree", "graduate"),
        ("Recent graduates only", "graduate"),
        ("Ukończone studia wyższe", "graduate"),
        ("Bachelor's degree in Computer Science", "degree"),
        ("We build software for studios", None),
    ],
)
def test_students_and_graduates(stated, text, status):
    assert value(stated(text).status) == status


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("3rd year students or above", StudyYears(3)),
        ("At least in the 3rd year of studies", StudyYears(3)),
        ("Students in their third or fourth year", StudyYears(3, 4)),
        ("Studenci od 3 roku studiów", StudyYears(3)),
        ("Studenci 3. roku wzwyż", StudyYears(3)),
        ("Jesteś studentem/tką 2-4 roku kierunków technicznych", StudyYears(2, 4)),
        ("Studenci III–V roku", StudyYears(3, 5)),
        ("Student IV lub V roku", StudyYears(4, 5)),
        ("Student trzeciego roku", StudyYears(3, 3)),
        ("Completed at least 2 years of university studies", StudyYears(3, is_completed=True)),
        ("Studia: ukończony 2 rok", StudyYears(3, is_completed=True)),
        ("Po 2. roku studiów", StudyYears(3, is_completed=True)),
        ("Final-year students", StudyYears(3, from_the_end=1)),
        ("Students in their penultimate year", StudyYears(2, from_the_end=2)),
        ("Studenci ostatniego roku studiów", StudyYears(3, from_the_end=1)),
        # Not about studies
        ("At least 2 years of experience", None),
        ("A degree and 2 years of experience", None),
        ("Last year, 200 students joined us", None),
        ("W tym roku szukamy studentów", None),
        ("Studenci, 2 lata doświadczenia", None),
        ("Work with 3rd year plans", None),
    ],
)
def test_year_of_studies(stated, text, years):
    assert value(stated(text).years) == years


@pytest.mark.parametrize(
    ("text", "dates"),
    [
        (
            "Your graduation date is between December 2027 and July 2028",
            DateRange(Dates(2027, 12, 12), Dates(2028, 7, 7)),
        ),
        ("Graduating in 2028 or later", DateRange(Dates(2028), None)),
        ("Expected graduation: June 2028", DateRange(Dates(2028, 6, 6), Dates(2028, 6, 6))),
        ("Graduation no earlier than spring 2028", DateRange(Dates(2028, 3, 6), None)),
        ("You will graduate by the end of 2028", DateRange(None, Dates(2028))),
        ("Class of 2028 or 2029", DateRange(Dates(2028), Dates(2029))),
        ("Ukończenie studiów w 2028 lub później", DateRange(Dates(2028), None)),
        (
            "Planowana data ukończenia studiów: 06.2028",
            DateRange(Dates(2028, 6, 6), Dates(2028, 6, 6)),
        ),
        ("Summer 2027 internship, graduating in 2028", DateRange(Dates(2028), Dates(2028))),
        ("Our graduate program 2027 starts soon", None),
        ("You are close to graduation", None),
        ("Internship from June 2027 to August 2027", None),
    ],
)
def test_graduation_dates(stated, text, dates):
    assert value(stated(text).graduation) == dates


def _languages(found):
    return [(*one.value, one.is_optional) for one in found.languages]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # A stated CEFR level is taken as it is.
        ("English C1", [("en", "C1", True, False)]),
        ("English at B2/C1 level", [("en", "B2", True, False)]),
        (
            "Comfortable in English and Polish (minimum B2 level)",
            [("en", "B2", True, False), ("pl", "B2", True, False)],
        ),
        (
            "Znasz język polski i angielski na poziomie min. B2",
            [("pl", "B2", True, False), ("en", "B2", True, False)],
        ),
        ("English - C1, Polish - B1", [("en", "C1", True, False), ("pl", "B1", True, False)]),
        ("Język angielski na poziomie B2", [("en", "B2", True, False)]),
        # Words only suggest a level.
        ("Working proficiency in English", [("en", "B2", False, False)]),
        ("Płynnie komunikujesz się w j. polskim", [("pl", "B2", False, False)]),
        ("Biegła znajomość języka polskiego", [("pl", "B2", False, False)]),
        ("Komunikatywny angielski", [("en", "B1", False, False)]),
        ("Native Polish speaker", [("pl", "C2", False, False)]),
        (
            "Fluent English and basic Polish",
            [("en", "B2", False, False), ("pl", "A2", False, False)],
        ),
        ("Upper-intermediate English", [("en", "B2", False, False)]),
        ("Dobra znajomość języka angielskiego", [("en", "B2", False, False)]),
        # Demanded, without a level
        ("Ability to communicate effectively in English", [("en", None, False, False)]),
        ("Znajomość języka niemieckiego", [("de", None, False, False)]),
        ("Polish is required", [("pl", None, False, False)]),
        (
            "Knowledge of English and Polish",
            [("en", None, False, False), ("pl", None, False, False)],
        ),
        # Wishes
        ("German is a plus", [("de", None, False, True)]),
        ("Nice to have: German, French", [("de", None, False, True), ("fr", None, False, True)]),
        ("Mile widziany język niemiecki", [("de", None, False, True)]),
        ("Polish B2 preferred", [("pl", "B2", True, True)]),
        (
            "Swobodnie mówisz po angielsku (język niemiecki będzie dodatkowym plusem)",
            [("en", "B2", False, False), ("de", None, False, True)],
        ),
        ("What would be a plus\nGerman B1", [("de", "B1", True, True)]),
        # No demand
        ("Fluent in English or Polish", []),
        ("Fluent English/Polish", []),
        ("We analyse the Polish market", []),
        ("Our German customers", []),
        ("Free English classes", []),
        ("Send your CV in English", []),
        ("Polish is not required", []),
        ("Możliwość posługiwania się j. angielskim na co dzień", []),
        ("Good communication skills", []),
        ("The team speaks many languages", []),
    ],
)
def test_languages(stated, text, expected):
    assert sorted(_languages(stated(text)), key=str) == sorted(expected, key=str)


def test_the_clearest_words_about_a_language_count(stated):
    text = "German is a plus\nWe speak English\nFluent English\nEnglish B1 in writing"
    assert _languages(stated(text)) == [("en", "B1", True, False), ("de", None, False, True)]


def test_a_quote_is_short_and_in_the_words_of_the_listing(stated):
    line = "• Dostępność: min. 30 h w tygodniu, " + "także zdalnie " * 30
    quote = stated(line).weekly_hours.quote
    assert quote.startswith("Dostępność: min. 30 h w tygodniu")
    assert len(quote) <= 200
    assert quote.endswith("…")


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Biuro: ul. Przykładowa 12, Warszawa", "ul. Przykładowa 12"),
        ("Biuro: ulica Zmyślona 3", "ulica Zmyślona 3"),
        ("Office at al. Wymyślona 7a", "al. Wymyślona 7a"),
        ("Plac Testowy 1", "Plac Testowy 1"),
        ("Location: Warsaw, Poland (Przykładowa 4)", "Przykładowa 4"),
        ("Location: Warsaw (Floor 12)", None),
        ("Warsaw office (Team 42 and friends)", None),
        ("Warszawa, 5 dni urlopu", None),
    ],
)
def test_office_address(text, address):
    assert office_address(text) == address


def test_nothing_is_read_into_an_empty_listing(stated):
    assert not any(stated(""))


def test_a_long_listing_is_read_quickly(stated):
    """No pattern may take ages on words that almost match."""
    text = "\n".join(words * 2000 for words in ("English and and ", "po polsku i ", "od 1-2 lub "))
    started = time.monotonic()
    assert stated(text).weekly_hours is None
    assert time.monotonic() - started < 5
