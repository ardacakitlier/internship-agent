"""What kind of work a title names, so that the analytics page can count positions.

Read from the title alone, without AI. A title that names no kind of work is 'other', because a
wrong group would be worse than none.
"""

import re
from typing import Literal

from ..text import normalize

Position = Literal[
    "backend", "frontend", "fullstack", "mobile", "data", "ai", "infrastructure", "testing",
    "security", "embedded", "software", "support", "other",
]  # fmt: skip

# The first rule that fits decides, so what says more about the work comes first: a 'Mobile QA
# Intern' tests, and a 'Data Platform Intern' works with data. Words are compared without accents.
_RULES: tuple[tuple[Position, str], ...] = (
    ("fullstack", r"full ?-?stack"),
    ("testing", r"qa|quality assurance|test|tests|tester\w*|testing|testow\w*|sdet"),
    ("security", r"security|cyber\w*|soc|pentest\w*"),
    (
        "embedded",
        r"embedded|firmware|fpga|robot\w*|iot|hardware|electronics?|elektronik\w*|plc|automatyk\w*",
    ),
    ("mobile", r"mobile|mobiln\w*|android|ios|flutter|react native"),
    ("infrastructure", r"devops|sre|site reliability"),
    (
        "ai",
        r"ai(?!-)|ml|mlops|machine learning|deep learning|llms?|nlp|computer vision|"
        r"artificial intelligence|sztuczn\w+ inteligencj\w*|uczeni\w+ maszynow\w*",
    ),
    (
        "data",
        r"data|dane|danych|analytics|analytical|business intelligence|bi|etl|sql|databases?",
    ),
    ("frontend", r"front ?-?end|react|angular|vue|web|website|ui (?:developer|engineer)"),
    ("backend", r"back ?-?end|api|django|spring|php|(?:asp)?\.net|node\.?js"),
    (
        "infrastructure",
        r"cloud|infrastructure|infrastruktur\w*|platforms?|networks?|linux|"
        r"administra(?:cj|tor)\w* (?:system|siec)\w*|systems? administrat\w+",
    ),
    (
        "software",
        r"software|developers?|programmer|programming|programist\w*|programowani\w*|oprogramowani\w*|"
        r"python|java|javascript|typescript|golang|rust|c\+\+|c#|tooling|internal tools",
    ),
    (
        "support",
        r"help ?-?desk|service desk|(?:technical|application|user) support|"
        r"support (?:engineer|specialist|technician)|wsparci\w+ (?:techniczn|informatyczn)\w+",
    ),
)
_PATTERNS = tuple(
    (position, re.compile(rf"(?<![\w-])(?:{words})(?![\w+#])")) for position, words in _RULES
)
_IT = re.compile(r"\bIT\b")  # In small letters it is an English word.


def position_of(title: str) -> Position:
    text = normalize(title)
    named = (position for position, words in _PATTERNS if words.search(text))
    return next(named, "support" if _IT.search(title) else "other")
