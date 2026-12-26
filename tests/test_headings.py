"""A heading counts for everything below it, whatever stands between it and the address.

The names of places are partly made up. If a rule only knew some cities, these tests would fail.
"""

import time

import pytest

from internship_agent.recipient import find_recipient

JOBS = "jobs@acme.example"
REQUEST = f"Send your CV to {JOBS}."
# One heading in a line
FOR_OTHERS = """
London
Zorblax
New Zorblax
London & Zorblax
LONDON
London (UK)
**Zorblax**
[Zorblax]
- Zorblax
2. Zorblax
b) Zorblax
London office
The Zorblax office
For the London office:
In our Zorblax branch
Our Zorblax office is hiring:
Internships in our London office
Location: London
Office: Zorblax
Sales team
Sales
Marketing and sales
Customer service
Human Resources
IT
IT department
US
Robotics lab
Team: Payments
Senior engineers
Java developers
Experienced hires
Working students in Zorblax
Teachers
Volunteers
Other locations
Other positions
Part-time roles
For the marketing role
For applicants outside Poland
UK applicants only
London only
Also available in Zorblax
Only for London
If you live in Zorblax:
Do you live in London?
Zorblax based?
Would you rather work in Zorblax?
We are also hiring in Zorblax:
Applying in Germany
Applications from abroad
Hiring for our Zorblax lab
For candidates based in Zorblax.
If you live in Germany.
London office.
Zorblax is hiring too.
Kraków
Biuro w Krakowie
Oddział Zorblax
Dział sprzedaży
Księgowość
Praca w Krakowie
Nasza siedziba w Zorblaxie
Dla kandydatów z Krakowa:
Jeśli mieszkasz w Zorblaxie:
Kandydaci z Krakowa
Kontakt dla kandydatów z Krakowa:
Tylko Kraków
Inne lokalizacje
Pozostałe oferty
Czy mieszkasz w Krakowie?
"""
HARMLESS = """
Warsaw
Warszawa
Warsaw office
Our office in Warsaw
Biuro w Warszawie
Location: Warsaw, Poland
Internship in Warsaw
For the Warsaw office:
Python Intern
For the Python Intern position:
For this internship
Acme Warsaw
Join Acme
Join us
Dołącz do nas
Interested?
Sounds interesting?
Ready to apply?
How to apply
How to apply?
Application process
Applications
Next steps
Contact
Kontakt
Aplikuj
Jak aplikować?
Rekrutacja
About us
O nas
What we offer
Oferujemy
Requirements
Wymagania
Salary
Start date: July 2027
Deadline: 30 June 2027
"""
# What stood between a heading and the address when the heading was forgotten
BETWEEN = [
    "",
    "How to apply\n",
    "How to apply:\n",
    "Interested?\n",
    "Application process\n",
    "Jak aplikować\n",
    "Join us!\n",
    "Apply now\nNext steps\n",
    "We are ten people there.\nHow to apply\n",
    "Requirements\n- Python\n- Good English\nWhat we offer\n- Paid internship\nHow to apply\n",
]
ABOVE = [
    "Backend internship in Warsaw.\n",
    "About us\nWe make maps.\nRequirements\nPython\nSQL\nWhat we offer\nFlexible hours\n",
    "Oferujemy:\n• płatny staż\n• elastyczne godziny\n",
]


def lines(text: str) -> list[str]:
    return text.strip().splitlines()


@pytest.fixture
def find(make_job):
    def recipient(text: str):
        return find_recipient(make_job(source="greenhouse", description=text))

    return recipient


@pytest.mark.parametrize("heading", lines(FOR_OTHERS))
def test_nothing_between_a_heading_and_the_address_hides_for_whom_it_is(find, heading) -> None:
    found = [
        text
        for above in ABOVE
        for between in BETWEEN
        if find(text := f"{above}{heading}\n{between}{REQUEST}")
    ]
    assert not found


@pytest.mark.parametrize("heading", lines(HARMLESS))
def test_a_heading_about_this_opening_changes_nothing(find, heading) -> None:
    lost = [
        text
        for above in ABOVE
        for between in BETWEEN
        if not find(text := f"{above}{heading}\n{between}{REQUEST}")
    ]
    assert not lost


@pytest.mark.parametrize(
    "text",
    [
        """Acme is a small software company from Warsaw. We build maps for cities.
        About the role
        You will work with our data team on real projects.
        Requirements
        - Python and SQL
        - Good English
        - Student status
        What we offer
        - 20 hours a week
        - Friendly team
        - Office in the city centre
        How to apply""",
        """Python Intern
        Warsaw, Poland | Hybrid | Part-time
        What you'll do
        Clean and analyse data
        Write reports
        Help with dashboards
        Who you are
        You study computer science or a similar field
        You are curious
        Benefits
        Private healthcare
        Multisport card
        Free coffee and fruit
        Interested?""",
        """O nas
        Tworzymy mapy dla miast.
        Czym będziesz się zajmować
        Analizą danych i raportami.
        Wymagania
        Python
        Komunikatywność
        Mile widziane
        Docker
        Co oferujemy
        Prywatna opieka medyczna
        Karta sportowa
        Praca hybrydowa
        Aplikuj""",
        """Job description
        Help our engineers test the platform.
        Skills
        Java
        Spring
        Location
        Warsaw
        Duration
        3 months
        Start date
        July 2027
        Salary
        30 PLN per hour
        Application""",
    ],
)
def test_the_lists_of_a_normal_listing_are_no_headings_for_others(find, text: str) -> None:
    text = "\n".join(line.strip() for line in text.splitlines())
    assert find(f"{text}\n{REQUEST}").address == JOBS


@pytest.mark.parametrize(
    ("below", "is_found"),
    [
        ("How to apply\n", False),  # The odd line stands right above the request.
        ("We are ten people there.\nHow to apply\n", False),  # It begins a text.
        ("Good English\nHow to apply\n", True),  # The list goes on.
        ("What we offer\nFlexible hours\nHow to apply\n", True),  # The next list begins.
    ],
)
def test_a_line_of_a_list_that_is_not_understood(find, below: str, is_found: bool) -> None:
    text = f"Backend internship in Warsaw.\nRequirements\nPython\nplanning things\n{below}{REQUEST}"
    assert bool(find(text)) is is_found


def test_a_short_heading_that_is_not_understood_stays_a_doubt(find) -> None:
    for between in BETWEEN:
        assert find(f"Backend internship in Warsaw.\nzorblax\n{between}{REQUEST}") is None


@pytest.mark.parametrize("above", ABOVE)
@pytest.mark.parametrize(
    "heading",
    ["Everything about our friends on the other continents",
     "What our friends on the other continents can expect:",
     "Have you met our friends on the other continents?"],
)  # fmt: skip
def test_a_long_heading_that_is_not_understood_is_a_doubt_until_the_next_list(
    find, above, heading
) -> None:
    if not heading.endswith("continents") or above == ABOVE[0]:  # In a list, it is a line of that.
        assert find(f"{above}{heading}\nHow to apply\n{REQUEST}") is None
    text = f"{above}{heading}\nRequirements\nPython\nHow to apply\n{REQUEST}"
    assert find(text).address == JOBS


@pytest.mark.parametrize(
    "after",
    [
        "\n(London office)", " (for Zorblax)", " Only for the London office.",
        "\nOnly for the Zorblax office.", "\nLondon applicants only.",
        "\nThis section is for the London office only.", " The above applies to Zorblax only.",
        " This address is for London.",
    ],
)  # fmt: skip
def test_what_is_said_after_the_address_counts_too(find, after: str) -> None:
    assert find(f"Backend internship in Warsaw.\nHow to apply\n{REQUEST}{after}") is None


@pytest.mark.parametrize(
    "before",
    ["The following is for the London office.", "These instructions are for Zorblax applicants.",
     "This section is for the London office only."],
)  # fmt: skip
def test_a_sentence_can_say_for_whom_the_next_ones_are(find, before: str) -> None:
    assert find(f"Backend internship in Warsaw.\n{before}\nHow to apply\n{REQUEST}") is None


def test_a_request_above_a_heading_for_others_is_not_theirs(find) -> None:
    assert find(f"How to apply\n{REQUEST}\nLondon office\nWe opened it in 2020.").address == JOBS


def test_the_preview_shows_the_headings_above_the_request(find) -> None:
    text = f"Backend internship.\nAcme Warsaw\nHow to apply\n{REQUEST}"
    assert find(text).sentence == f"Acme Warsaw | How to apply | {REQUEST}"
    many = f"About us\nRequirements\nWhat we offer\nContact\n{REQUEST}"
    assert find(many).sentence == f"Requirements | What we offer | Contact | {REQUEST}"
    far = f"Acme Warsaw\nWe make maps.\nHow to apply\n{REQUEST}"
    assert find(far).sentence == f"How to apply | {REQUEST}", "only what stands right above"


@pytest.mark.parametrize(
    "text",
    ["a " * 100_000, "Sales & " * 30_000, "For " * 50_000, "London\n" * 20_000, "(" * 100_000,
     "- " * 80_000, "office in " * 30_000, "#a" * 80_000, "@\n" * 60_000, "engineers " * 30_000],
)  # fmt: skip
def test_strange_texts_do_not_stop_the_program(find, text: str) -> None:
    start = time.perf_counter()
    find(f"{text}\nHow to apply\n{REQUEST}")
    find(f"{text}:")
    assert time.perf_counter() - start < 5
