"""Command line: setup, check, preview, start, demo."""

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
from .demo import ConsoleChat, run_demo
from .filters import passes
from .profile import Profile, load_profile
from .settings import Settings, load_settings
from .sources import SourceError
from .sources.adzuna import Adzuna
from .store import Store, StoreError
from .telegram import TelegramChat, TelegramError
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

    def log_in_to_gmail() -> None:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(settings.gmail_address, settings.gmail_app_password)

    with http_client() as client:
        telegram = TelegramChat(client, settings.telegram_token, settings.telegram_chat_id)
        adzuna = Adzuna(client, settings.adzuna_app_id, settings.adzuna_app_key)
        print(f"✅ Profil / Profile: {profile.name}")
        show("CV", True, find_cv)
        show("Telegram", bool(settings.telegram_token), lambda: telegram.call("getMe", {}))
        show("Gmail", bool(settings.gmail_app_password), log_in_to_gmail)
        show(
            "Adzuna",
            bool(settings.adzuna_app_key),
            lambda: adzuna.fetch(lambda job: passes(job, profile.accept_remote)),
        )
        for model in (settings.assess_model, settings.letter_model):
            show(
                f"Claude ({model})",
                settings.use_claude,
                lambda model=model: anthropic.Anthropic().models.retrieve(model),  # type: ignore[misc]
            )
    mode = "GERÇEK / REAL" if settings.send_emails else "deneme / test (SEND_EMAILS=false)"
    print(f"Mail: {mode}")


def preview(settings: Settings) -> None:
    """Real listings printed here. Nothing is stored, sent or written to Telegram."""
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
        app.search_and_offer()
        print("\nElenenler / Filtered out:")
        for stored in store.jobs("rejected"):
            reasons = "; ".join(stored.decision.cons) if stored.decision else ""
            print(f"  {stored.job.title} ({stored.job.company}): {reasons}")
        store.close()


def start(settings: Settings) -> None:
    profile = _profile(settings)
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise SetupProblem("Telegram ayarlı değil / is not set up: internship-agent setup")
    if settings.send_emails and not (settings.gmail_address and settings.gmail_app_password):
        raise SetupProblem("SEND_EMAILS=true, ama Gmail ayarlı değil / but Gmail is not set up")
    with http_client() as client:
        store = Store(settings.private / "agent.db")
        chat = TelegramChat(client, settings.telegram_token, settings.telegram_chat_id)
        app = App(settings, profile, client, store, chat, settings.home / profile.cv_path)
        try:
            serve(app, chat, store, settings.run_at)
        finally:
            store.close()


_COMMANDS: dict[str, tuple[Callable[[Settings], None], str]] = {
    "setup": (setup, "answer questions to create your profile and keys"),
    "check": (check, "test every connection"),
    "preview": (preview, "search now and print the results, without sending anything"),
    "start": (start, "run every day and talk to you on Telegram"),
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
    args = parser.parse_args()
    try:
        _COMMANDS[args.command][0](load_settings())
    except (SetupProblem, StoreError) as problem:
        sys.exit(str(problem))
    except httpx.HTTPError as error:
        sys.exit(f"Network problem: {type(error).__name__}")
    except KeyboardInterrupt:
        print()
