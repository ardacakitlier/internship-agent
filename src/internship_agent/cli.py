"""Command line: setup, check, preview, start, usage, dashboard, demo."""

import argparse
import imaplib
import logging
import smtplib
import sys
from collections.abc import Callable
from dataclasses import replace

import anthropic
import httpx
import yaml
from pydantic import ValidationError

from .app import App, http_client, serve
from .budget import AiBudget, open_ledger
from .demo import ConsoleChat, print_not_offered, run_demo
from .filters import passes
from .inbox import InboxError, open_inbox
from .profile import Profile, load_profile
from .settings import Settings, SettingsError, load_settings
from .sources import SourceError
from .sources.adzuna import Adzuna
from .store import Store, StoreError
from .telegram import TelegramChat, TelegramError
from .texts import Texts
from .wizard import run_wizard, wait_for_chat


class SetupProblem(Exception):
    """Something the student has to fix. Shown without a traceback."""


def _profile(settings: Settings) -> Profile:
    path = settings.private / "profile.yaml"
    if not path.exists():
        raise SetupProblem(f"{path} yok / not found. Önce / First: internship-agent setup")
    try:
        return load_profile(path)
    except (ValidationError, yaml.YAMLError) as error:
        raise SetupProblem(f"{path}:\n{error}") from error


def setup(settings: Settings) -> None:
    def find_chat(token: str) -> str | None:
        with http_client() as client:
            try:
                return wait_for_chat(TelegramChat(client, token).updates)
            except TelegramError as error:
                print(error)
                return None

    run_wizard(settings.home, find_chat)


def check(settings: Settings) -> None:
    profile = _profile(settings)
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
            InboxError,
            SetupProblem,
            anthropic.AnthropicError,
            imaplib.IMAP4.error,
            smtplib.SMTPException,
            OSError,
        ) as error:
            print(f"❌ {name}: {error}")
        else:
            print(f"✅ {name}")

    def find_cv() -> None:
        if not cv.is_file():
            raise SetupProblem(f"{cv} yok / not found")

    def find_model(name: str) -> None:
        """Asks only whether the model exists, which is free."""
        try:
            anthropic.Anthropic().models.retrieve(name)
        except TypeError as error:  # what the library raises without credentials
            raise SetupProblem("giriş ya da anahtar yok / no sign-in or key") from error

    def log_in_to_gmail() -> None:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(settings.gmail_address, settings.gmail_app_password)

    def read_inbox() -> None:
        with open_inbox(settings.gmail_address, settings.gmail_app_password):
            pass

    with http_client() as client:
        telegram = TelegramChat(client, settings.telegram_token, settings.telegram_chat_id)
        adzuna = Adzuna(client, settings.adzuna_app_id, settings.adzuna_app_key)
        print(f"✅ Profil / Profile: {profile.name}")
        show("CV", True, find_cv)
        show("Telegram", bool(settings.telegram_token), lambda: telegram.call("getMe", {}))
        show("Gmail", bool(settings.gmail_app_password), log_in_to_gmail)
        show(
            "Gmail: gelen kutusu / inbox", settings.read_alerts or settings.read_replies, read_inbox
        )
        show(
            "Adzuna",
            bool(settings.adzuna_app_key),
            lambda: adzuna.fetch(lambda job: passes(job, profile.accept_remote)),
        )
        for model in (settings.assess_model, settings.letter_model):
            show(
                f"Claude ({model})",
                settings.use_claude,
                lambda model=model: find_model(model),  # type: ignore[misc]
            )
    print(f"AI: {settings.ai_mode}")
    mode = "GERÇEK / REAL" if settings.send_emails else "deneme / test (SEND_EMAILS=false)"
    print(f"Mail: {mode}")


def preview(settings: Settings) -> None:
    """Real listings printed here. Nothing is sent or written to Telegram.

    The listings are not stored either. AI requests and answers are: they count against the same
    limits as `start`, and `start` does not have to ask again.
    """
    profile = _profile(settings)
    with http_client() as client:
        store = Store(":memory:")
        chat = ConsoleChat()
        app = App(
            replace(settings, send_emails=False),
            profile,
            client,
            store,
            chat,
            settings.home / profile.cv_path,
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
    text = Texts(_profile(settings).message_language)
    # Asking what was used must not create a database.
    ledger = open_ledger(settings) if settings.database.exists() else Store(":memory:")
    try:
        print(AiBudget(ledger, settings).report(text))
    finally:
        ledger.close()


def start(settings: Settings) -> None:
    profile = _profile(settings)
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise SetupProblem("Telegram ayarlı değil / is not set up: internship-agent setup")
    if settings.send_emails and not (settings.gmail_address and settings.gmail_app_password):
        raise SetupProblem("SEND_EMAILS=true, ama Gmail ayarlı değil / but Gmail is not set up")
    with http_client() as client:
        store = Store(settings.database)
        chat = TelegramChat(client, settings.telegram_token, settings.telegram_chat_id)
        app = App(settings, profile, client, store, chat, settings.home / profile.cv_path)
        try:
            serve(app, chat, store, settings.run_at)
        finally:
            app.close()
            store.close()


def dashboard(is_demo: bool, port: int, browser: bool) -> None:
    from .dashboard.server import PortInUse, run_dashboard  # slow to load, and only needed here

    try:
        run_dashboard(load_settings, is_demo, port, browser)
    except PortInUse as problem:
        raise SetupProblem(str(problem)) from problem


# Commands without options of their own.
_COMMANDS: dict[str, tuple[Callable[[Settings], None], str]] = {
    "setup": (setup, "answer questions to create your profile and keys"),
    "check": (check, "test every connection"),
    "preview": (preview, "search now and print the results, without sending anything"),
    "start": (start, "run every day and talk to you on Telegram"),
    "usage": (usage, "show how much AI was used, and what is left of your limits"),
    "demo": (lambda _: run_demo(), "see the whole flow offline, with made-up data"),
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

    parser = argparse.ArgumentParser(prog="internship-agent", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, summary) in _COMMANDS.items():
        commands.add_parser(name, help=summary)
    page = commands.add_parser("dashboard", help="open InternOS, the web page about all of this")
    page.add_argument("--demo", action="store_true", help="with made-up data, and no accounts")
    page.add_argument("--port", type=int, choices=range(1024, 65536), default=8765, metavar="PORT")
    page.add_argument("--no-browser", action="store_true", help="only print the address")
    args = parser.parse_args()
    try:
        if args.command == "dashboard":
            dashboard(args.demo, args.port, not args.no_browser)
        else:
            _COMMANDS[args.command][0](load_settings())
    except (SetupProblem, SettingsError, StoreError) as problem:
        sys.exit(str(problem))
    except httpx.HTTPError as error:
        sys.exit(f"Network problem: {type(error).__name__}")
    except KeyboardInterrupt:
        print()
