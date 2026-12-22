"""Keys and switches, read from .env."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


@dataclass(frozen=True)
class Settings:
    home: Path
    adzuna_app_id: str
    adzuna_app_key: str
    telegram_token: str
    telegram_chat_id: str
    gmail_address: str
    gmail_app_password: str
    use_claude: bool
    assess_model: str
    letter_model: str
    send_emails: bool
    read_alerts: bool
    run_at: str

    @property
    def private(self) -> Path:
        return self.home / "private"


def _is_on(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_settings(home: Path | None = None) -> Settings:
    home = home or Path(os.environ.get("INTERNSHIP_AGENT_HOME", "."))
    env_file = home / ".env"
    if env_file.exists():
        # The Claude SDK reads its own key from the environment.
        key = dotenv_values(env_file).get("ANTHROPIC_API_KEY")
        if key:
            os.environ.setdefault("ANTHROPIC_API_KEY", key)
    values = {**dotenv_values(env_file), **os.environ}

    def get(name: str, default: str = "") -> str:
        return (values.get(name) or default).strip()

    return Settings(
        home=home,
        adzuna_app_id=get("ADZUNA_APP_ID"),
        adzuna_app_key=get("ADZUNA_APP_KEY"),
        telegram_token=get("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=get("TELEGRAM_CHAT_ID"),
        gmail_address=get("GMAIL_ADDRESS"),
        gmail_app_password=get("GMAIL_APP_PASSWORD").replace(" ", ""),
        use_claude=_is_on(get("USE_CLAUDE")),
        assess_model=get("ASSESS_MODEL", "claude-haiku-5-5"),
        letter_model=get("LETTER_MODEL", "claude-opus-5-6"),
        send_emails=_is_on(get("SEND_EMAILS")),
        read_alerts=_is_on(get("READ_JOB_ALERTS")),
        run_at=get("RUN_AT", "08:00"),
    )
