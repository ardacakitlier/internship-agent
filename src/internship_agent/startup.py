"""What a program needs before it starts: the student's profile and the student's own chat."""

import httpx
import yaml
from pydantic import ValidationError

from .profile import Profile, load_profile, without_values
from .settings import Settings
from .telegram import TelegramChat


class SetupProblem(Exception):
    """Something the student has to fix. Shown without a traceback."""


def own_profile(settings: Settings) -> Profile:
    path = settings.private / "profile.yaml"
    if not path.exists():
        raise SetupProblem(f"{path} yok / not found. Önce / First: internship-agent setup")
    try:
        return load_profile(path)
    except (ValidationError, yaml.YAMLError, UnicodeDecodeError) as error:
        raise SetupProblem(f"{path}:\n{without_values(error)}") from None


def own_chat(client: httpx.Client, settings: Settings) -> TelegramChat:
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise SetupProblem("Telegram ayarlı değil / is not set up: internship-agent telegram")
    # The number of a group begins with a minus. Every member would see what is written there.
    if not (settings.telegram_chat_id.isascii() and settings.telegram_chat_id.isdigit()):
        raise SetupProblem(
            "TELEGRAM_CHAT_ID bir kişi değil / is not a person: internship-agent telegram"
        )
    return TelegramChat(client, settings.telegram_token, settings.telegram_chat_id)
