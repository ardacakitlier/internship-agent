"""The whole flow without any account, network or real person: internship-agent demo

With `--telegram`, the same made-up listings go to the student's own bot, to try every button there.
"""

import html
import re
import tempfile
import time
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime
from email.message import EmailMessage
from pathlib import Path

from .application_method import method_of
from .bot import Bot
from .cv import CvDetails
from .cv_files import CvFiles, plan_cv
from .cv_pdf import write_cv
from .drafts import FileDrafts
from .models import Job
from .pipeline import search
from .profile import Profile
from .replies import find_replies
from .rules import RuleAssistant
from .sources import JobFilter
from .store import Store, StoredJob
from .telegram import Chat, Event, Keyboard, TelegramChat, TelegramError
from .texts import Language, Texts
from .transit import RoughCommute

_POLL_SECONDS = 25
_RETRY_SECONDS = 5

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
        source="greenhouse",
        title="Backend Internship (Python)",
        company="Made-up Maps",
        location="Warszawa",
        url="https://example.com/jobs/1",
        description="You will build backend services in Python and SQL with our data team. "
        "12 hours per week. Office: ul. Przykładowa 5. Send your CV to jobs@made-up-maps.example. "
        "Data protection officer: iod@made-up-maps.example",
        lat=52.2300,
        lon=20.9840,
    ),
    Job(
        source="greenhouse",
        title="Summer Internship: Data Tools",
        company="Invented Analytics",
        location="Warsaw",
        url="https://example.com/jobs/2",
        description="Join us in July and August. Python, SQL, Git and backend basics.",
    ),
    Job(
        source="greenhouse",
        title="Staż w dziale IT",
        company="Zmyślona Firma",
        location="Warszawa",
        url="https://example.com/jobs/3",
        description="Python i SQL. Wymagamy: język polski biegle. 30 godzin na tydzień.",
    ),
    Job(
        source="greenhouse",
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

    def send_file(self, name: str, content: bytes, caption: str) -> int:
        return self.send(f"{caption}\n[ {name} ]")

    def remove_buttons(self, message_id: int) -> None:
        pass


class DemoSource:
    name = "demo"

    def fetch(self, wanted: JobFilter) -> Sequence[Job]:
        return [job for job in DEMO_JOBS if wanted(job)]


class DemoInbox:
    """Holds one answer to the email with this id."""

    def __init__(self, mail_id: str) -> None:
        message = EmailMessage()
        message["From"] = "Made-up Maps <jobs@made-up-maps.example>"
        message["Subject"] = "Re: Backend Internship (Python)"
        message["In-Reply-To"] = mail_id
        message.set_content("Hello Alex,\n\nwe would like to invite you to a short video call.")
        self._mail = bytes(message)

    def find(self, since: date) -> list[str]:
        return ["1"]

    def headers(self, numbers: Sequence[str]) -> Iterator[tuple[str, bytes]]:
        for number in numbers:
            yield number, self._mail

    def message(self, number: str) -> bytes:
        return self._mail


def show_answer(store: Store, bot: Bot) -> None:
    """The same rules read this email that read the real inbox."""
    (application,) = store.sent_applications()
    now = datetime.now(UTC)
    inbox = DemoInbox(application.mail_id or "")
    for reply in find_replies(
        inbox, [application], now.date(), DEMO_PROFILE.email, store.knows_reply, now
    ):
        stored = store.job(application.job_id)
        assert stored is not None
        question = bot.report_reply(reply.kind, [stored])
        store.add_reply(reply.key, reply.kind, reply.received_at, stored.id, question)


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


class _Demo:
    """The real bot with a made-up student, a database in memory, and drafts as files."""

    def __init__(self, chat: Chat, folder: Path, language: Language) -> None:
        self.profile = DEMO_PROFILE.model_copy(update={"message_language": language})
        self.store = Store(":memory:")
        # Its buttons stay in the chat. With these numbers, they never name a real listing.
        self.store.continue_from_backup()
        self.cv, self.outbox = folder / "cv.pdf", folder / "outbox"
        self.cv.write_bytes(
            write_cv(plan_cv(self.profile, CvDetails(), None).document, datetime.now(UTC)).content
        )
        self._assistant = RuleAssistant()
        self.bot = Bot(
            chat=chat,
            store=self.store,
            profile=self.profile,
            assistant=self._assistant,
            drafts=FileDrafts(self.outbox),
            cvs=CvFiles(self.store, self.cv, folder / "cv"),
            search=self.offer_again,
            run_at=None,
        )

    def search(self) -> list[StoredJob]:
        commute = RoughCommute((self.profile.home.lat, self.profile.home.lon))
        result = search(
            [DemoSource()], self.store, self.profile, self._assistant, commute, lambda _: None
        )
        for stored in result.offers:
            self.bot.offer(stored)
            self.store.set_status(stored.id, "offered")
        return result.offers

    def offer_again(self) -> None:
        for stored in self.store.jobs("offered"):
            self.bot.offer(stored)


def run_demo() -> None:
    with tempfile.TemporaryDirectory() as folder:
        demo = _Demo(ConsoleChat(), Path(folder), "en")
        store, bot = demo.store, demo.bot
        print("=== 1. Search ===")
        offers = demo.search()
        print_not_offered(store)

        first = next(o for o in offers if method_of(o.job) == "email")
        print("\n=== 2. The student presses Prepare application ===")
        bot.handle(Event(message_id=0, action=f"apply:{first.id}"))
        print("\n=== 3. The student presses the button that saves the draft ===")
        draft = store.draft(first.id)
        assert draft is not None and draft.message_id is not None
        bot.handle(Event(message_id=draft.message_id, action=f"gmail:{first.id}"))
        print("\n=== 4. The student types the address into Gmail, sends the email by hand and")
        print("       presses I applied. An answer arrives ===")
        bot.handle(Event(message_id=0, action=f"manual:{first.id}"))
        show_answer(store, bot)
        bot.handle(Event(message_id=0, action=f"interview:{first.id}"))
        store.close()


def run_telegram_demo(chat: TelegramChat, language: Language) -> None:
    """Until Ctrl+C. Nothing of the student's profile, CV or listings is opened for it."""
    text = Texts(language)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        demo = _Demo(chat, Path(folder), language)
        chat.send(text("demo_start"))
        demo.search()
        print("Telegram'a bak, bitirmek için Ctrl+C / Look at Telegram, and stop with Ctrl+C.")
        print(f"Uydurma CV / Made-up CV: {demo.cv}")
        try:
            while True:
                try:
                    for event in chat.events(_POLL_SECONDS):
                        demo.bot.handle(event)
                except TelegramError as error:
                    print(error)
                    time.sleep(_RETRY_SECONDS)
        except KeyboardInterrupt:
            chat.send(text("demo_end"))
        saved = len(list(demo.outbox.glob("*.eml")))
        demo.store.close()
    print(f"🧪 {saved} deneme taslağı kaydedildi, 0 mail gönderildi / trial drafts saved, 0 sent")
