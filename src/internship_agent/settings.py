"""Keys and switches, read from .env."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args
from zoneinfo import ZoneInfo

from dotenv import dotenv_values

AiMode = Literal["free", "economy", "quality"]
Effort = Literal["low", "medium"]


class SettingsError(Exception):
    """A line in .env cannot be used. Shown without a traceback."""


@dataclass(frozen=True)
class CallLimits:
    per_day: int
    per_month: int


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: float
    output: float
    cache_read: float | None = None
    cache_write: float | None = None


# Mode: (listings read by the AI, letters written or changed by the AI) per day.
_CALLS_PER_DAY: dict[AiMode, tuple[int, int]] = {
    "free": (0, 0),
    "economy": (10, 3),
    "quality": (30, 10),
}
# Without its own setting, a month allows 20 full days. New listings do not fill every day, so
# this only stops a month in which something keeps using up the daily limit.
_FULL_DAYS_PER_MONTH = 20


def default_limits(mode: AiMode) -> tuple[CallLimits, CallLimits]:
    """For reading listings, and for letters."""
    assessments, letters = _CALLS_PER_DAY[mode]
    return (
        CallLimits(assessments, assessments * _FULL_DAYS_PER_MONTH),
        CallLimits(letters, letters * _FULL_DAYS_PER_MONTH),
    )


# The Anthropic library refuses more than this without streaming.
_MOST_OUTPUT_TOKENS = 21_333


@dataclass(frozen=True)
class AccountFiles:
    """Both are secrets. `client` comes from Google's console, `token` from the sign-in."""

    folder: Path

    @property
    def client(self) -> Path:
        return self.folder / "client.json"

    @property
    def token(self) -> Path:
        return self.folder / "token.json"


@dataclass(frozen=True)
class Settings:
    home: Path
    adzuna_app_id: str
    adzuna_app_key: str
    telegram_token: str
    telegram_chat_id: str
    gmail_address: str
    gmail_app_password: str
    has_claude_key: bool  # the key itself stays in the environment, for the Claude SDK
    ai_mode: AiMode
    assess_model: str
    letter_model: str
    assess_limits: CallLimits
    letter_limits: CallLimits
    assess_max_tokens: int
    letter_max_tokens: int
    budget_timezone: ZoneInfo
    prices: dict[str, Price]
    read_alerts: bool
    read_replies: bool
    calendar_url: str  # whoever knows it can read the calendar
    run_at: str | None  # None: no search of its own, only when the student asks

    @property
    def private(self) -> Path:
        return self.home / "private"

    @property
    def database(self) -> Path:
        return self.private / "agent.db"

    @property
    def cv_details(self) -> Path:
        return self.private / "cv.yaml"

    @property
    def cvs(self) -> Path:
        """The versions of the CV that this program made or put into a draft."""
        return self.private / "cv"

    @property
    def gmail(self) -> AccountFiles:
        """The sign-in for drafts. A backup leaves it out."""
        return AccountFiles(self.private / "gmail")

    @property
    def outbox(self) -> Path:
        """Drafts of test mode, as files."""
        return self.private / "outbox"

    @property
    def running(self) -> Path:
        """What belongs to running programs and not to the student: locks and a log."""
        return self.private / "run"

    @property
    def daily_lock(self) -> Path:
        return self.running / "daily.lock"

    @property
    def bot_lock(self) -> Path:
        return self.running / "bot.lock"

    @property
    def use_claude(self) -> bool:
        return self.ai_mode != "free"


def _is_on(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _ai_mode(chosen: str, use_claude: str) -> AiMode:
    """AI_MODE decides. USE_CLAUDE is the older switch and counts only when AI_MODE is not set."""
    if not chosen:
        return "economy" if _is_on(use_claude) else "free"
    for mode in get_args(AiMode):
        if chosen.lower() == mode:
            return mode  # type: ignore[no-any-return]
    # Guessing here could start paid calls, or quietly stop them.
    raise SettingsError(f"AI_MODE={chosen}: use free, economy or quality")


def _number(name: str, value: str, lowest: int, highest: int | None = None) -> int:
    if not value.isascii() or not value.isdigit():
        raise SettingsError(f"{name}={value}: use a whole number")
    number = int(value)
    if number < lowest or (highest is not None and number > highest):
        allowed = f"{lowest} or more" if highest is None else f"{lowest} to {highest}"
        raise SettingsError(f"{name}={value}: use {allowed}")
    return number


def _timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError) as error:
        raise SettingsError(f"AI_BUDGET_TIMEZONE={name}: this time zone is not known") from error


def _time_of_day(name: str, value: str) -> str | None:
    if value.lower() == "off":
        return None
    match = re.fullmatch(r"([0-9]{1,2}):([0-9]{1,2})", value)
    if match is None or int(match[1]) > 23 or int(match[2]) > 59:
        raise SettingsError(f"{name}={value}: use a time from 00:00 to 23:59, or off")
    return f"{int(match[1]):02}:{int(match[2]):02}"


def _read_env(path: Path) -> dict[str, str | None]:
    try:
        return dotenv_values(path)
    except UnicodeDecodeError as error:
        raise SettingsError(f"{path}: save this file as UTF-8") from error


def _calendar_url(value: str) -> str:
    if value and not value.startswith(("https://", "webcal://")):
        # Without the value: it is a secret.
        raise SettingsError("CALENDAR_ICS_URL: use an address that begins with https://")
    return value


def _prices(value: str) -> dict[str, Price]:
    """Read 'model:input/output', or 'model:input/output/cache_read/cache_write', with commas."""
    prices: dict[str, Price] = {}
    for entry in filter(None, (part.strip() for part in value.split(","))):
        match = re.fullmatch(r"([\w.-]+)\s*:\s*([\d.]+(?:\s*/\s*[\d.]+)+)", entry)
        try:
            numbers = [float(number) for number in match[2].split("/")] if match else []
        except ValueError:
            numbers = []
        if match is None or len(numbers) not in {2, 4}:
            raise SettingsError(f"AI_PRICES: cannot read {entry!r}, use model:input/output")
        prices[match[1]] = Price(*numbers)
    return prices


def demo_settings(home: Path, **values: str) -> Settings:
    """Made-up settings. Reads no .env file and nothing from this computer's environment."""
    return _settings(home, values)


def home_folder() -> Path:
    return Path(os.environ.get("INTERNSHIP_AGENT_HOME", "."))


def load_settings(home: Path | None = None) -> Settings:
    home = home or home_folder()
    values = _read_env(home / ".env")
    if key := values.get("ANTHROPIC_API_KEY"):
        # The Claude SDK reads its own key from the environment.
        os.environ.setdefault("ANTHROPIC_API_KEY", key)
    return _settings(home, {**values, **os.environ})


def settings_for_a_warning(home: Path) -> Settings:
    """Only what a message to the student needs, for when another setting is wrong."""
    values = {**_read_env(home / ".env"), **os.environ}
    names = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "RUN_AT")
    try:
        return _settings(home, {name: values.get(name) for name in names})
    except SettingsError:  # RUN_AT itself
        return _settings(home, {name: values.get(name) for name in names[:2]})


def _settings(home: Path, values: Mapping[str, str | None]) -> Settings:
    def get(name: str, default: str = "") -> str:
        return (values.get(name) or default).strip()

    def limits(day_name: str, month_name: str, default: CallLimits) -> CallLimits:
        day = _number(day_name, get(day_name, str(default.per_day)), 0)
        month = get(month_name, str(day * _FULL_DAYS_PER_MONTH))
        return CallLimits(day, _number(month_name, month, 0))

    def output_tokens(name: str, default: int) -> int:
        return _number(name, get(name, str(default)), 1000, _MOST_OUTPUT_TOKENS)

    ai_mode = _ai_mode(get("AI_MODE"), get("USE_CLAUDE"))
    assessments, letters = default_limits(ai_mode)
    return Settings(
        home=home,
        adzuna_app_id=get("ADZUNA_APP_ID"),
        adzuna_app_key=get("ADZUNA_APP_KEY"),
        telegram_token=get("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=get("TELEGRAM_CHAT_ID"),
        gmail_address=get("GMAIL_ADDRESS"),
        gmail_app_password=get("GMAIL_APP_PASSWORD").replace(" ", ""),
        has_claude_key=bool(get("ANTHROPIC_API_KEY")),
        ai_mode=ai_mode,
        assess_model=get("ASSESS_MODEL", "claude-haiku-5-5"),
        letter_model=get("LETTER_MODEL", "claude-opus-5-6"),
        assess_limits=limits("AI_ASSESSMENTS_PER_DAY", "AI_ASSESSMENTS_PER_MONTH", assessments),
        letter_limits=limits("AI_LETTERS_PER_DAY", "AI_LETTERS_PER_MONTH", letters),
        assess_max_tokens=output_tokens("ASSESS_MAX_TOKENS", 4000),
        letter_max_tokens=output_tokens("LETTER_MAX_TOKENS", 8000),
        budget_timezone=_timezone(get("AI_BUDGET_TIMEZONE", "Europe/Warsaw")),
        prices=_prices(get("AI_PRICES")),
        read_alerts=_is_on(get("READ_JOB_ALERTS")),
        read_replies=_is_on(get("READ_REPLIES")),
        calendar_url=_calendar_url(get("CALENDAR_ICS_URL")),
        run_at=_time_of_day("RUN_AT", get("RUN_AT", "08:00")),
    )
