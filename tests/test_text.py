import pytest

from internship_agent.text import find_application_email, html_to_text, normalize


def test_normalize_removes_accents() -> None:
    assert normalize("  Staż  w Łodzi ") == "staz w lodzi"


def test_html_keeps_line_breaks_and_entities() -> None:
    assert html_to_text("<p>R&amp;D</p><ul><li>Python</li><li>SQL</li></ul>") == "R&D\nPython\nSQL"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Apply: jobs@example.com. Data protection: iod@example.com", "jobs@example.com"),
        ("Administrator danych: iod@example.org", None),
        ("Contact rodo@example.org or privacy@example.org", None),
        ("Need help? accommodations@example.com", None),
        ("CV na adres anna.nowak@example.org.", "anna.nowak@example.org"),
        ("anna@example.org or tom@example.org", None),
        ("anna@example.org, rekrutacja@example.org", "rekrutacja@example.org"),
        ("christopher@example.com, hr@example.com", "hr@example.com"),
        ("christopher@example.com, maria@example.com", None),
        ("no address here", None),
    ],
)
def test_application_email(text: str, expected: str | None) -> None:
    assert find_application_email(text) == expected
