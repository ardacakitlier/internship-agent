"""The command line: every command of `internship-agent`."""

import argparse
import imaplib
import logging
import signal
import sqlite3
import sys
import webbrowser
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path

import anthropic
import httpx

from . import windows_task
from .agenda import overdue_since, regular_blocks
from .app import App, build_drafts, serve
from .backup import Backup, BackupError, restore_backup, write_backup
from .budget import AiBudget, open_ledger
from .cv_commands import CvCommands, CvProblem, read_details
from .daily import run_today
from .demo import ConsoleChat, print_not_offered, run_demo, run_telegram_demo
from .drafts import FileDrafts
from .filters import passes
from .google_account import AccountError, check_account, sign_in, sign_out
from .ics import CalendarError, download, read_calendar, write_calendar
from .inbox import InboxError, open_inbox
from .locks import only_one
from .settings import Settings, SettingsError, load_settings
from .sources import SourceError
from .sources.adzuna import Adzuna
from .startup import SetupProblem, drafts_account, own_chat, own_profile
from .store import LAST_RUN, LINKED_CALENDAR, Store, StoreError
from .telegram import TelegramChat, TelegramError
from .texts import Language, Texts
from .web import http_client
from .wizard import connect_telegram, run_wizard

NEVER_SENDS = "InternOS e-posta göndermez, sen gönderirsin / InternOS sends no email, only you do"


def _language(settings: Settings) -> Language:
    """What the profile says, and Turkish as long as there is none."""
    try:
        return own_profile(settings).message_language
    except SetupProblem:
        return "tr"


def setup(settings: Settings) -> None:
    with http_client() as client:
        run_wizard(settings.home, lambda token, owner: TelegramChat(client, token, owner))


def telegram(settings: Settings) -> None:
    with http_client() as client:
        connect_telegram(
            settings.home,
            lambda token, owner: TelegramChat(client, token, owner),
            settings.telegram_token,
            _language(settings),
        )


@contextmanager
def _only_bot(settings: Settings) -> Iterator[None]:
    """Telegram gives every press to one program only, so a second one would take them away."""
    with only_one(settings.bot_lock) as is_only:
        if not is_only:
            raise SetupProblem("InternOS Telegram'da zaten çalışıyor / is running already")
        yield


def check(settings: Settings) -> None:
    profile = own_profile(settings)
    cv = settings.home / profile.cv_path

    def show(name: str, is_set: bool, test: Callable[[], object]) -> None:
        if not is_set:
            print(f"➖ {name}: ayarlı değil / not set")
            return
        try:
            test()
        except (
            TelegramError,
            SourceError,
            CalendarError,
            InboxError,
            SetupProblem,
            CvProblem,
            anthropic.AnthropicError,
            imaplib.IMAP4.error,
            AccountError,
            OSError,
        ) as error:
            print(f"❌ {name}: {error}")
        else:
            print(f"✅ {name}")

    def find_cv() -> None:
        if not cv.is_file():
            raise SetupProblem(f"{cv} yok / not found")
        if not cv.stat().st_size:
            raise SetupProblem(f"{cv} boş / is empty")

    def find_model(name: str) -> None:
        """Asks only whether the model exists, which is free."""
        try:
            anthropic.Anthropic().models.retrieve(name)
        except TypeError as error:  # what the library raises without credentials
            raise SetupProblem("giriş ya da anahtar yok / no sign-in or key") from error

    def read_inbox() -> None:
        with open_inbox(settings.gmail_address, settings.gmail_app_password):
            pass

    with http_client() as client:
        adzuna = Adzuna(client, settings.adzuna_app_id, settings.adzuna_app_key)
        print(f"✅ Profil / Profile: {profile.name}")
        show("CV", True, find_cv)
        details = settings.cv_details
        show(details.name, details.exists(), lambda: read_details(details))
        show(
            "Telegram",
            bool(settings.telegram_token),
            lambda: own_chat(client, settings).call("getMe", {}),
        )
        show(
            "Gmail: taslaklar / drafts",
            settings.gmail.token.exists(),
            lambda: check_account(settings.gmail, drafts_account(settings)),
        )
        show(
            "Gmail: gelen kutusu / inbox", settings.read_alerts or settings.read_replies, read_inbox
        )
        show(
            "Adzuna",
            bool(settings.adzuna_app_key),
            lambda: adzuna.fetch(lambda job: passes(job, profile.accept_remote)),
        )
        show(
            "Takvim / Calendar",
            bool(settings.calendar_url),
            lambda: read_calendar(download(client, settings.calendar_url), datetime.now(UTC)),
        )
        for model in (settings.assess_model, settings.letter_model):
            show(
                f"Claude ({model})",
                settings.use_claude,
                lambda model=model: find_model(model),  # type: ignore[misc]
            )
    print(f"AI: {settings.ai_mode}")
    print(NEVER_SENDS)


def preview(settings: Settings) -> None:
    """Real listings printed here. Nothing is sent or written to Telegram.

    The listings are not stored either. AI requests and answers are: they count against the same
    limits as `start`, and `start` does not have to ask again.
    """
    profile = own_profile(settings)
    with http_client() as client:
        store = Store(":memory:")
        chat = ConsoleChat()
        app = App(
            settings,
            profile,
            client,
            store,
            chat,
            settings.home / profile.cv_path,
            FileDrafts(settings.outbox),
        )
        try:
            app.search_and_offer()
            print_not_offered(store)
            if settings.use_claude:
                print(f"\n{app.budget.report(Texts(profile.message_language))}")
        finally:
            app.close()
            store.close()


def usage(settings: Settings) -> None:
    text = Texts(own_profile(settings).message_language)
    # Asking what was used must not create a database.
    ledger = open_ledger(settings) if settings.database.exists() else Store(":memory:")
    try:
        print(AiBudget(ledger, settings).report(text))
    finally:
        ledger.close()


def start(settings: Settings) -> None:
    profile = own_profile(settings)
    with _only_bot(settings), http_client() as client:
        chat = own_chat(client, settings)
        store = Store(settings.database)
        cv, drafts = settings.home / profile.cv_path, build_drafts(settings)
        app = App(settings, profile, client, store, chat, cv, drafts)
        try:
            serve(app, chat, settings.run_at)
        finally:
            app.close()
            store.close()


def daily(settings: Settings, action: str) -> None:
    """Whether the search begins by itself every day, without this window and without `start`."""
    if action == "off":
        was_on = windows_task.switch_off()
        print("✅ Kapatıldı / Switched off" if was_on else "➖ Zaten kapalı / Was off already")
        return
    if action == "on":
        own_profile(settings)
        with http_client() as client:
            own_chat(client, settings)
        if not settings.run_at:
            raise SetupProblem("RUN_AT=off: önce bir saat yaz / set a time first, RUN_AT=08:00")
        windows_task.switch_on(settings.home, settings.run_at, datetime.now(UTC))
    _show_daily(settings)


_TASK_STATES: dict[windows_task.State, str] = {
    "on": "✅ Günlük çalışma açık / The daily run is on",
    "paused": "⏸ Windows'ta duraklatılmış / Paused in Windows",
    "off": "➖ Günlük çalışma kapalı / The daily run is off",
}


def _show_daily(settings: Settings) -> None:
    print(_TASK_STATES[windows_task.state()])
    print(f"Saat / Time: {settings.run_at or 'RUN_AT=off'} (Polonya / Poland)")
    now = datetime.now(UTC)
    with closing(_existing_store(settings)) as store:
        run, last_run = run_today(store, now), store.get_meta(LAST_RUN)
    if last_run == run.day.isoformat():
        print(f"Bugün / Today: bitti / done, {run.told} ilan yazıldı / listings told")
    elif run.search is not None:
        print("Bugün / Today: arandı, mesaj bekliyor / searched, the message is waiting")
    elif run.tries:
        print(f"Bugün / Today: {run.tries} deneme, kaynak okunamadı / tries, nothing could be read")
    else:
        print("Bugün / Today: henüz aranmadı / no search yet")
    if since := overdue_since(now, settings.run_at, last_run):
        print(f"⚠️ Biten son çalışma / Last run that finished: {since:%d.%m.%Y}")
    try:
        own_profile(settings)
    except SetupProblem as problem:
        print(f"⚠️ Bu yüzden çalışamıyor / This keeps it from running: {problem}")
    if last_run != run.day.isoformat():
        print("Ayrıntılar / Details: private/run/daily.log")
    print("Aç, kapat / On, off: internship-agent daily on | off")


def gmail(settings: Settings, action: str) -> None:
    """Whether drafts go into the student's Gmail. Without it, they are only files."""
    files = settings.gmail
    if action == "off":
        if not files.token.exists():
            print("➖ Zaten bağlı değil / Was not connected")
            return
        is_revoked = sign_out(files)
        print("✅ Bağlantı kaldırıldı / Disconnected")
        if not is_revoked:
            print(
                "⚠️ Google izni geri aldığını doğrulamadı. Buradan kaldır / Google did not confirm "
                "it. Remove the access here: https://myaccount.google.com/permissions"
            )
        return
    if action == "on":
        _connect_gmail(settings)
    if not files.token.exists():
        print("➖ Gmail bağlı değil, taslaklar dosya olur / Not connected, drafts are files")
        print("Bağla / Connect: internship-agent gmail on")
        return
    check_account(files, drafts_account(settings))
    print("✅ Gmail bağlı, taslak oluşturabilirim / Connected, drafts can be created")
    print(NEVER_SENDS)


def _connect_gmail(settings: Settings) -> None:
    account = drafts_account(settings)
    if not settings.gmail.client.exists():
        raise SetupProblem(
            f"Önce Google'dan inen dosyayı buraya koy / First put the file from Google here:\n"
            f"{settings.gmail.client}\n"
            "Adım adım / Step by step: docs/gmail.md"
        )

    def open_page(address: str) -> None:
        print(
            "Tarayıcıda Google açılıyor. Şifreni yalnızca orada yaz, buraya değil.\n"
            "Google'ın taslaklar için ayrı bir izni yok, bu yüzden 'taslakları yönetme ve e-posta "
            "gönderme' yazar. InternOS'ta gönderen bir kod yok.\n"
            "Google opens in your browser. Type your password only there, never here.\n"
            "Google has no permission for drafts alone, so it says 'manage drafts and send "
            "emails'. InternOS has no code that sends."
        )
        if not webbrowser.open(address):
            print(f"Bu adresi aç / Open this address:\n{address}")

    sign_in(settings.gmail, account, open_page)
    print("`start` çalışıyorsa yeniden başlat / Restart `start` if it is running")


def demo(settings_of: Callable[[], Settings], on_telegram: bool) -> None:
    if not on_telegram:
        run_demo()
        return
    settings = settings_of()
    with _only_bot(settings), http_client() as client:
        run_telegram_demo(own_chat(client, settings), _language(settings))


def _regular_classes(store: Store) -> list[str]:
    return [
        f"{day} {block.start:%H:%M}-{block.end:%H:%M} {block.label}"
        for day, blocks in regular_blocks(store.calendar_events(), datetime.now(UTC)).items()
        for block in blocks
    ]


def _file(name: str | None) -> Path:
    if not name:
        raise SetupProblem("Dosya adı gerekli / A file name is needed: calendar import FILE.ics")
    return Path(name)


def import_calendar(settings: Settings, path: Path) -> None:
    """Copy a calendar file into the private database. A new import of the same name replaces it."""
    if not path.is_file():
        raise SetupProblem(f"{path} yok / not found")
    if path.stem == LINKED_CALENDAR:
        raise SetupProblem(f"'{LINKED_CALENDAR}': başka bir ad ver / choose another file name")
    try:
        events = read_calendar(path.read_bytes(), datetime.now(UTC))
    except CalendarError as error:
        raise SetupProblem(f"{path}: {error}") from error
    settings.private.mkdir(parents=True, exist_ok=True)
    with closing(Store(settings.database)) as store:
        store.save_calendar(path.stem, events)
        print(f"✅ {path.stem}: {len(events)} etkinlik / events")
        classes = _regular_classes(store)
    if classes:
        print("Her hafta / Every week:", *classes, sep="\n  ")


def export_calendar(settings: Settings, path: Path) -> None:
    """Write the interviews to come into a new file, for any other calendar."""
    with closing(_existing_store(settings)) as store:
        interviews = store.interviews(datetime.now(UTC))
    if not interviews:
        raise SetupProblem("Takvimde görüşme yok / There is no interview to come")
    try:
        with path.open("xb") as file:
            file.write(write_calendar(interviews, datetime.now(UTC), "InternOS"))
    except FileExistsError as error:
        raise SetupProblem(f"{path} zaten var / already exists") from error
    print(f"✅ {path}: {len(interviews)} görüşme / interviews")


def list_calendars(settings: Settings) -> None:
    with closing(_existing_store(settings)) as store:
        for calendar in store.calendars():
            print(f"{calendar.name}: {calendar.events} etkinlik / events ({calendar.saved_at} UTC)")
        if not store.calendars():
            print("Takvim yok / No calendars. internship-agent calendar import FILE.ics")


def remove_calendar(settings: Settings, name: str) -> None:
    """The copy goes. The file that it came from stays."""
    with closing(_existing_store(settings)) as store:
        if not store.delete_calendar(name):
            raise SetupProblem(f"{name}: böyle bir takvim yok / there is no such calendar")
    print(f"✅ {name}: silindi / removed")


def _existing_store(settings: Settings) -> Store:
    # Asking must not create a database.
    return Store(settings.database if settings.database.exists() else ":memory:")


def calendar(settings: Settings, action: str, name: str | None) -> None:
    if action == "import":
        import_calendar(settings, _file(name))
    elif action == "export":
        export_calendar(settings, _file(name))
    elif action == "remove":
        remove_calendar(settings, name or "")
    else:
        list_calendars(settings)


def cv(settings: Settings, action: str, number: int | None, open_it: bool) -> None:
    profile = own_profile(settings)
    # Only a new version is worth a new database.
    is_new = action == "build" and not settings.database.exists()
    with closing(Store(settings.database) if is_new else _existing_store(settings)) as store:
        CvCommands(settings, profile, store).run(action, number, open_it)


def backup(settings: Settings, target: Path | None, allow_missing: bool = False) -> None:
    made = write_backup(settings, target, datetime.now(UTC), allow_missing)
    print(f"{'⚠️' if made.missing else '✅'} {made.path}: {made.files} dosya / files")
    _print_missing(made)
    print(
        "Anahtarların (.env) ve Gmail bağlantın içinde değil. / "
        "Your keys (.env) and the sign-in to Gmail are not in it."
    )
    print(
        "⚠️ Bu dosya şifreli değil ve kişisel verilerini içeriyor: CV'n, mektupların, takvimin. "
        "Kimseyle paylaşma, internete yükleme. Bu bilgisayarda ya da kendi diskinde sakla.\n"
        "This file is not encrypted and holds personal data: your CV, letters and calendar. "
        "Do not share it or upload it. Keep it on this computer or on your own disk."
    )
    if target is None:
        print("Başka bir diske de kopyala. / Copy it to another disk as well.")
    with suppress(SetupProblem):  # A mistake in the profile is no reason to have no backup.
        cv = (settings.home / own_profile(settings).cv_path).resolve()
        if not cv.is_relative_to(settings.private.resolve()):
            print(f"⚠️ İçinde değil / Not in it: {cv}")


def _print_missing(made: Backup) -> None:
    if made.missing:
        names = ", ".join(made.missing)
        print(f"Dosyası eksik CV'ler / Versions of the CV with a missing file: {names}")


def restore(settings: Settings, path: Path, allow_missing: bool = False) -> None:
    made = restore_backup(settings, path, allow_missing)
    print(
        f"{'⚠️' if made.missing else '✅'} {settings.private}: {made.files} dosya / files, "
        f"{made.made_at.astimezone():%Y-%m-%d}"
    )
    _print_missing(made)
    print(
        "O günden sonra yaptıkların burada yok. Yeniden başvurmadan önce Gmail'de Taslaklar'a ve "
        "Gönderilenler'e bak.\nWhat happened after that day is not here. Look into Drafts and Sent "
        "before you apply again."
    )
    if not (settings.home / ".env").exists():
        print("Anahtarların için / For your keys: internship-agent setup")


def dashboard(is_demo: bool, port: int, browser: bool, in_container: bool) -> None:
    from .dashboard.server import CannotListen, run_dashboard  # slow to load, only needed here

    try:
        run_dashboard(load_settings, is_demo, port, browser, in_container)
    except CannotListen as problem:
        raise SetupProblem(str(problem)) from problem


def _stop(*_: object) -> None:
    """Shutting down the computer or a container ends the program as Ctrl+C does."""
    raise KeyboardInterrupt


# Commands without options of their own.
_COMMANDS: dict[str, tuple[Callable[[Settings], None], str]] = {
    "setup": (setup, "answer questions to create your profile and keys"),
    "telegram": (telegram, "connect your Telegram bot, and only that"),
    "check": (check, "test every connection"),
    "preview": (preview, "search now and print the results, without sending anything"),
    "start": (start, "talk to you on Telegram, and search every day unless RUN_AT=off"),
    "usage": (usage, "show how much AI was used, and what is left of your limits"),
}


def main() -> None:
    # Windows consoles often default to an encoding without Turkish and Polish letters.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M")
    # At INFO, httpx logs full addresses, and those contain the Telegram and Adzuna keys.
    for noisy in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    signal.signal(signal.SIGTERM, _stop)

    parser = argparse.ArgumentParser(prog="internship-agent", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, summary) in _COMMANDS.items():
        commands.add_parser(name, help=summary)
    trial = commands.add_parser("demo", help="see the whole flow offline, with made-up data")
    trial.add_argument(
        "--telegram", action="store_true", help="the same made-up data in your own Telegram bot"
    )
    page = commands.add_parser("dashboard", help="open InternOS, the web page about all of this")
    page.add_argument("--demo", action="store_true", help="with made-up data, and no accounts")
    page.add_argument("--port", type=int, choices=range(1024, 65536), default=8765, metavar="PORT")
    page.add_argument("--no-browser", action="store_true", help="only print the address")
    page.add_argument("--container", action="store_true", help="for Docker, see compose.yaml")
    copy = commands.add_parser("backup", help="copy your data into one file, without your keys")
    copy.add_argument("to", nargs="?", type=Path, help="a folder or a new .zip file")
    back = commands.add_parser("restore", help="bring a backup back, into an empty private folder")
    back.add_argument("file", type=Path)
    for one in (copy, back):
        one.add_argument(
            "--allow-missing", action="store_true", help="also when the file of a CV is lost"
        )
    diary = commands.add_parser("calendar", help="bring in a timetable, or take interviews out")
    diary.add_argument("action", choices=("import", "export", "list", "remove"))
    diary.add_argument("name", nargs="?", help="an .ics file; for `remove` the name in the list")
    alone = commands.add_parser(
        "daily", help="Windows: search every day without `start`, and tell you on Telegram"
    )
    alone.add_argument("action", nargs="?", default="status", choices=("on", "off", "status"))
    mail = commands.add_parser(
        "gmail", help="connect your Gmail for drafts, which only you can send"
    )
    mail.add_argument("action", nargs="?", default="status", choices=("on", "off", "status"))
    papers = commands.add_parser("cv", help="make, check and choose versions of your CV")
    papers.add_argument(
        "action",
        nargs="?",
        default="list",
        choices=("list", "check", "build", "use", "own", "remove", "letter"),
    )
    papers.add_argument(
        "number",
        nargs="?",
        type=int,
        help="a listing for check, build and letter; a version for use and remove",
    )
    papers.add_argument("--open", action="store_true", help="show the new PDF")
    args = parser.parse_args()
    try:
        if args.command == "dashboard":
            dashboard(args.demo, args.port, not args.no_browser, args.container)
        elif args.command == "demo":
            demo(load_settings, args.telegram)
        elif args.command == "backup":
            backup(load_settings(), args.to, args.allow_missing)
        elif args.command == "restore":
            restore(load_settings(), args.file, args.allow_missing)
        elif args.command == "calendar":
            calendar(load_settings(), args.action, args.name)
        elif args.command == "daily":
            daily(load_settings(), args.action)
        elif args.command == "gmail":
            gmail(load_settings(), args.action)
        elif args.command == "cv":
            cv(load_settings(), args.action, args.number, args.open)
        else:
            _COMMANDS[args.command][0](load_settings())
    except (SetupProblem, SettingsError, StoreError, CvProblem, BackupError) as problem:
        sys.exit(str(problem))
    except AccountError as problem:
        again = "\nYeniden bağla / Connect again: internship-agent gmail on"
        sys.exit(f"Gmail: {problem}{again if problem.problem == 'expired' else ''}")
    except TelegramError as problem:  # in the trial, `start` goes on after one
        sys.exit(f"Telegram: {problem}")
    except sqlite3.Error as error:
        sys.exit(f"Veritabanı kullanılamıyor / The database cannot be used: {error}")
    except OSError as error:  # a full disk, or a file that belongs to somebody else
        sys.exit(f"{error.filename or type(error).__name__}: {error.strerror or 'failed'}")
    except httpx.HTTPError as error:
        sys.exit(f"Network problem: {type(error).__name__}")
    except KeyboardInterrupt:
        print()
