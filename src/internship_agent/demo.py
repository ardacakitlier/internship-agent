"""The whole flow without any account, network or real person: internship-agent demo"""

import html
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path

from .assistant import RuleAssistant
from .bot import Bot
from .mailer import FileMailer
from .models import Job
from .pipeline import search
from .profile import Profile
from .sources import JobFilter
from .store import Store
from .telegram import Event, Keyboard
from .text import find_application_email
from .transit import Point, distance

DEMO_PROFILE = Profile.model_validate(
    {
        "name": "Alex Example",
        "email": "alex@example.com",
        "links": {"github": "https://github.com/example"},
        "education": {
            "university": "Example University of Technology",
            "degree": "Computer Engineering",
            "year": 3,
        },
        "skills": ["Python", "JavaScript", "SQL", "Git"],
        "interests": ["backend", "data"],
        "projects": [
            {"name": "Tile Quest", "description": "a browser puzzle game written in JavaScript."}
        ],
        "languages": {"en": "B2", "pl": "A2"},
        "home": {"lat": 52.2206, "lon": 21.0110},
        "weekly_busy": {
            "mon": ["08:00-14:00 classes"],
            "tue": ["08:00-16:00 classes"],
            "wed": ["12:00-16:00 classes"],
            "thu": ["08:00-12:00 classes"],
        },
        "message_language": "en",
    }
)

DEMO_JOBS = (
    Job(
        source="demo",
        title="Backend Internship (Python)",
        company="Made-up Maps",
        location="Warszawa",
        url="https://example.com/jobs/1",
        description="You will build backend services in Python and SQL with our data team. "
        "12 hours per week. Office: ul. Przykładowa 5. Apply: jobs@example.com. "
        "Data protection officer: iod@example.com",
        lat=52.2300,
        lon=20.9840,
    ),
    Job(
        source="demo",
        title="Summer Internship: Data Tools",
        company="Invented Analytics",
        location="Warsaw",
        url="https://example.com/jobs/2",
        description="Join us in July and August. Python, SQL, Git and backend basics.",
    ),
    Job(
        source="demo",
        title="Staż w dziale IT",
        company="Zmyślona Firma",
        location="Warszawa",
        url="https://example.com/jobs/3",
        description="Python i SQL. Wymagamy: język polski biegle. 30 godzin na tydzień.",
    ),
    Job(
        source="demo",
        title="Senior Python Developer",
        company="Made-up Maps",
        location="Warszawa",
        url="https://example.com/jobs/4",
        description="Wymagany staż pracy: 5 lat.",
    ),
)


class ConsoleChat:
    """Prints what Telegram would show."""

    def __init__(self) -> None:
        self._last_id = 0

    def send(self, html_text: str, keyboard: Keyboard | None = None) -> int:
        self._last_id += 1
        with_links = re.sub(r'<a href="([^"]*)">([^<]*)</a>', r"\2: \1", html_text)
        print("\n" + html.unescape(re.sub(r"</?[bi]>", "", with_links)))
        for row in keyboard or []:
            print("   ".join(f"[ {button.text} ]" for button in row))
        return self._last_id

    def remove_buttons(self, message_id: int) -> None:
        pass


class DemoSource:
    name = "demo"

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        return [job for job in DEMO_JOBS if wanted(job)]


class DemoCommute:
    """A rough guess, so the demo does not have to download the city's timetable."""

    def minutes_to(self, target: Point) -> int | None:
        home = (DEMO_PROFILE.home.lat, DEMO_PROFILE.home.lon)
        return 10 + round(distance(home, target) / 250)


def print_not_offered(store: Store) -> None:
    """With the reasons, so that nothing disappears without an explanation."""
    undecided = [job for job in store.jobs("new") if job.decision and not job.decision.keep]
    for title, jobs in (
        ("Elenenler / Filtered out", store.jobs("rejected")),
        ("Kararsız, saklandı / Undecided, kept for later", undecided),
    ):
        if jobs:
            print(f"\n--- {title} ---")
        for stored in jobs:
            reasons = "; ".join(stored.decision.cons) if stored.decision else ""
            print(f"{stored.job.title} ({stored.job.company}): {reasons}")


def run_demo() -> None:
    with tempfile.TemporaryDirectory() as folder:
        cv = Path(folder) / "cv.pdf"
        cv.write_bytes(b"%PDF-1.4 demo")
        store = Store(":memory:")
        chat = ConsoleChat()
        assistant = RuleAssistant()
        bot = Bot(
            chat=chat,
            store=store,
            profile=DEMO_PROFILE,
            assistant=assistant,
            mailer=FileMailer(Path(folder)),
            cv=cv,
            search=lambda: None,
            run_at="08:00",
        )
        print("=== 1. Search ===")
        result = search(
            [DemoSource()], store, DEMO_PROFILE, assistant, DemoCommute(), lambda _: None
        )
        for stored in result.offers:
            bot.offer(stored)
            store.set_status(stored.id, "offered")
        print_not_offered(store)

        first = next(o for o in result.offers if find_application_email(o.job.description))
        print("\n=== 2. The student presses Apply ===")
        bot.handle(Event(message_id=0, action=f"apply:{first.id}"))
        print("\n=== 3. The student presses Send ===")
        draft = store.draft(first.id)
        assert draft is not None and draft.message_id is not None
        bot.handle(Event(message_id=draft.message_id, action=f"send:{first.id}"))
        store.close()
