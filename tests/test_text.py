from internship_agent.text import html_to_text, normalize


def test_normalize_removes_accents() -> None:
    assert normalize("  Staż  w Łodzi ") == "staz w lodzi"


def test_html_keeps_line_breaks_and_entities() -> None:
    assert html_to_text("<p>R&amp;D</p><ul><li>Python</li><li>SQL</li></ul>") == "R&D\nPython\nSQL"
