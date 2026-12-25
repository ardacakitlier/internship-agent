"""First-time setup: asks questions in the terminal and writes private/profile.yaml and .env."""

import re
import secrets
import shutil
import time
from collections.abc import Callable
from getpass import getpass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .models import CEFR_ORDER, SkillLevel
from .private_files import owner_only
from .profile import WEEKDAYS, BusyBlock, Profile, without_values
from .telegram import TelegramChat, TelegramError

Ask = Callable[[str], str]
MakeChat = Callable[[str, str], TelegramChat]  # from the token and the number of the owner

_DAYS = {
    "tr": ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"),
}
_SKILL_LEVELS: dict[str, SkillLevel] = {"1": "beginner", "2": "intermediate", "3": "advanced"}
_BOT_TOKEN = re.compile(r"[0-9]{5,}:[A-Za-z0-9_-]{30,}")
_MINUTES_TO_PAIR = 5
_CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without I, O, 0 and 1, which look alike
_COORDINATES = re.compile(r"^\s*(-?\d{1,2}\.\d+)\s*[,; ]\s*(-?\d{1,3}\.\d+)\s*$")


class Wizard:
    def __init__(
        self, ask: Ask, ask_secret: Ask, say: Callable[[str], None], language: str = "tr"
    ) -> None:
        self._ask = ask
        self._ask_secret = ask_secret
        self._say = say
        self._lang = language

    def _t(self, turkish: str, english: str) -> str:
        return turkish if self._lang == "tr" else english

    def _required(self, question: str) -> str:
        while not (answer := self._ask(f"{question}: ").strip()):
            self._say(self._t("Bu gerekli.", "This one is needed."))
        return answer

    def _optional(self, question: str) -> str:
        skip = self._t("boş geçebilirsin", "optional")
        return self._ask(f"{question} ({skip}): ").strip()

    def _list(self, question: str) -> list[str]:
        hint = self._t("virgülle ayır", "separate with commas")
        return [
            item.strip() for item in self._ask(f"{question} ({hint}): ").split(",") if item.strip()
        ]

    def _number(self, question: str, default: int) -> int:
        while True:
            answer = self._ask(f"{question} [{default}]: ").strip()
            if not answer:
                return default
            if answer.isdigit():
                return int(answer)
            self._say(self._t("Bir sayı yaz.", "Type a number."))

    def _yes(self, question: str) -> bool:
        return self._ask(f"{question} [e/h, y/n]: ").strip().lower() in {"e", "evet", "y", "yes"}

    def profile(self) -> dict[str, Any]:
        answer = self._ask("Dil / Language [tr/en]: ").strip().lower()
        self._lang = "en" if answer == "en" else "tr"
        t = self._t
        data: dict[str, Any] = {
            "message_language": self._lang,
            "name": self._required(t("Adın soyadın", "Full name")),
            "email": self._required(t("Başvuruda görünecek mailin", "Email shown to employers")),
            "phone": self._optional(t("Telefon", "Phone")),
        }
        github = self._optional("GitHub")
        linkedin = self._optional("LinkedIn")
        data["links"] = {k: v for k, v in (("github", github), ("linkedin", linkedin)) if v}
        data["education"] = {
            "university": self._required(t("Üniversiten", "University")),
            "degree": self._required(
                t("Bölümün (İngilizce, örn. Computer Engineering)", "Degree subject")
            ),
            "year": self._number(t("Kaçıncı sınıf", "Year of study"), 1),
            "graduation": self._optional(t("Mezuniyet (örn. 2028)", "Graduation year")),
        }
        data["about"] = self._optional(
            t("Kendini bir iki cümleyle anlat (İngilizce)", "One or two sentences about you")
        )
        data["skills"] = self._list(t("Bildiğin teknolojiler", "Technologies you know"))
        if levels := self._skill_levels(data["skills"]):
            data["skill_levels"] = levels
        data["interests"] = self._list(
            t("Hangi alanlarda staj istersin (İngilizce, örn. backend, data)", "Fields you want")
        )
        data["projects"] = self._projects()
        data["languages"] = self._languages()
        data["home"] = self._home()
        if campus := self._campus():
            data["campus"] = campus
        data["max_commute_minutes"] = self._number(
            t("En fazla kaç dakika yol gidersin", "Longest commute in minutes"), 60
        )
        data["accept_remote"] = self._yes(t("Uzaktan staj da olsun mu", "Include remote ones"))
        data["weekly_busy"] = self._week()
        return data

    def _skill_levels(self, skills: list[str]) -> dict[str, SkillLevel]:
        if not skills:
            return {}
        self._say(
            self._t(
                "Her birini ne kadar biliyorsun? 1: derste gördüm, 2: küçük bir programı kendim "
                "yazarım, 3: kendi başıma proje yaptım. Emin değilsen boş bırak.",
                "How well do you know each? 1: seen in a course, 2: I write a small program "
                "alone, 3: I made a project alone. Leave it empty if you are not sure.",
            )
        )
        levels: dict[str, SkillLevel] = {}
        for skill in skills:
            while answer := self._ask(f"{skill} [1-3]: ").strip():
                if answer in _SKILL_LEVELS:
                    levels[skill] = _SKILL_LEVELS[answer]
                    break
                self._say("1, 2, 3")
        return levels

    def _projects(self) -> list[dict[str, str]]:
        self._say(
            self._t(
                "Mektupta anlatılacak projeler. Bitirince boş bırak.",
                "Projects to mention in letters. Leave empty when done.",
            )
        )
        projects = []
        while name := self._ask(self._t("Proje adı: ", "Project name: ")).strip():
            projects.append(
                {
                    "name": name,
                    "description": self._required(
                        self._t("Ne yapıyor (İngilizce, bir cümle)", "What it does, one sentence")
                    ),
                    "url": self._optional("Link"),
                }
            )
        return projects

    def _languages(self) -> dict[str, str]:
        languages: dict[str, str] = {}
        question = self._t(
            "{} seviyen (A1-C2, bilmiyorsan boş)", "Your {} level (A1-C2, empty if none)"
        )
        names = {
            "en": self._t("İngilizce", "English"),
            "pl": self._t("Lehçe", "Polish"),
            "tr": self._t("Türkçe", "Turkish"),
        }
        for code, name in names.items():
            while level := self._ask(f"{question.format(name)}: ").strip().upper():
                if level in CEFR_ORDER:
                    languages[code] = level
                    break
                self._say("A1, A2, B1, B2, C1, C2")
        return languages

    def _home(self) -> dict[str, float]:
        self._say(
            self._t(
                "Evinin konumu: Google Maps'te evine sağ tıkla, en üstteki sayılara tıkla "
                "(kopyalanır) ve buraya yapıştır. Bu bilgi bilgisayarından çıkmaz.",
                "Home location: right-click your home in Google Maps, click the numbers at the "
                "top to copy them, and paste them here. This never leaves your computer.",
            )
        )
        while True:
            match = _COORDINATES.match(self._ask(self._t("Konum: ", "Location: ")))
            if match:
                return {"lat": float(match.group(1)), "lon": float(match.group(2))}
            self._say(self._t("Örnek: 52.2297, 21.0122", "Example: 52.2297, 21.0122"))

    def _campus(self) -> dict[str, float] | None:
        self._say(
            self._t(
                "Üniversitenin konumu, aynı şekilde. Ders çıkışı staja oradan gidersin. "
                "İstemiyorsan boş bırak.",
                "Your university's location, in the same way. After classes you go to work from "
                "there. Leave it empty to skip.",
            )
        )
        while answer := self._ask(self._t("Üniversite: ", "University: ")).strip():
            if match := _COORDINATES.match(answer):
                return {"lat": float(match.group(1)), "lon": float(match.group(2))}
            self._say(self._t("Örnek: 52.2297, 21.0122", "Example: 52.2297, 21.0122"))
        return None

    def _week(self) -> dict[str, list[str]]:
        self._say(
            self._t(
                "Dolu saatlerin (ders, spor). Örnek: 08:00-14:00 ders, 18:00-19:30 spor. "
                "Boş günü boş bırak.",
                "Your busy hours (classes, sport). Example: 08:00-14:00 classes, 18:00-19:30 gym. "
                "Leave a free day empty.",
            )
        )
        week: dict[str, list[str]] = {}
        for day, name in zip(WEEKDAYS, _DAYS[self._lang], strict=True):
            while True:
                blocks = [b.strip() for b in self._ask(f"{name}: ").split(",") if b.strip()]
                try:
                    for block in blocks:
                        BusyBlock.parse(block)
                except ValueError:
                    self._say(self._t("Örnek: 08:00-14:00 ders", "Example: 08:00-14:00 classes"))
                    continue
                if blocks:
                    week[day] = blocks
                break
        return week

    def telegram(self, make_chat: MakeChat, saved_token: str = "") -> dict[str, str]:
        """The token of the bot, and the one account that may use it. Nothing here is repeated.

        Anybody can write to a bot. So the owner is not the first person who writes, but the one
        who sends the code that only this window shows.
        """
        t = self._t
        self._say(
            t(
                "Yapıştırdığın bot anahtarı ekranda görünmez, bu normal. Yapıştırıp Enter'a bas.",
                "The token stays invisible while you paste it. Paste it and press Enter.",
            )
        )
        if saved_token:
            self._say(t("Boş geçersen kayıtlı anahtar kalır.", "Leave it empty to keep yours."))
        question = t("Telegram bot anahtarı (@BotFather): ", "Telegram bot token (@BotFather): ")
        token = self._ask_secret(question).strip() or saved_token
        if not token:
            return {}
        if not _BOT_TOKEN.fullmatch(token):
            self._say(
                t(
                    "Bu bir bot anahtarına benzemiyor, hiçbir şey kaydetmedim. BotFather'ın "
                    "verdiği satırın tamamını kopyala: sayılar, iki nokta, sonra uzun bir yazı.",
                    "This does not look like the token of a bot, so nothing was saved. Copy the "
                    "whole line from BotFather: digits, a colon, then a long text.",
                )
            )
            return {}
        chat, code = make_chat(token, ""), new_code()
        try:
            name = chat.call("getMe", {})["username"]
        except TelegramError as error:
            self._say(
                t(
                    f"Telegram'a bu anahtarla bağlanamadım, hiçbir şey kaydetmedim: {error}",
                    f"Telegram did not accept this token, so nothing was saved: {error}",
                )
            )
            return {}
        self._say(
            t(
                f"Botun: @{name}\nŞimdi Telegram'da https://t.me/{name} adresini aç, Başlat'a bas "
                f"ve bota şu kodu yaz: {code}\n{_MINUTES_TO_PAIR} dakika bekliyorum…",
                f"Your bot: @{name}\nNow open https://t.me/{name} in Telegram, press Start and "
                f"send it this code: {code}\nWaiting for {_MINUTES_TO_PAIR} minutes…",
            )
        )
        try:
            owner = wait_for_owner(chat.updates, code)
            if owner:
                chat.updates(0)  # tells Telegram that the code was read
                make_chat(token, owner).send(
                    t(
                        "✅ Bağlandı. Bundan sonra yalnızca bu Telegram hesabını dinlerim.",
                        "✅ Connected. From now on I only listen to this Telegram account.",
                    )
                )
        except TelegramError as error:
            self._say(str(error))
            owner = None
        if owner:
            self._say(t("Telegram bağlandı.", "Telegram connected."))
            return {"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_CHAT_ID": owner}
        self._say(
            t(
                "Kod gelmedi, hesabın bağlanmadı. Tekrar dene: internship-agent telegram",
                "The code did not arrive, so no account is connected. Try again: "
                "internship-agent telegram",
            )
        )
        # The owner of another bot is not taken over. For the same bot, everything stays.
        is_same = token == saved_token
        return {} if is_same else {"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_CHAT_ID": ""}

    def secrets(self, make_chat: MakeChat) -> dict[str, str]:
        t = self._t
        self._say(
            t(
                "\nŞimdi anahtarlar. Yazdıkların ekranda görünmez ve yalnızca bu bilgisayardaki "
                ".env dosyasına yazılır. Olmayanı boş geç, sonra ekleyebilirsin.",
                "\nNow the keys. What you type is hidden and only goes into the .env file on this "
                "computer. Leave out what you do not have, you can add it later.",
            )
        )
        values = self.telegram(make_chat)
        app_id = self._ask(t("Adzuna app id: ", "Adzuna app id: ")).strip()
        if app_id:
            values["ADZUNA_APP_ID"] = app_id
            values["ADZUNA_APP_KEY"] = self._ask_secret("Adzuna app key: ").strip()
        gmail = self._ask(t("Başvuru gönderecek Gmail adresin: ", "Gmail address to send from: "))
        if gmail := gmail.strip():
            values["GMAIL_ADDRESS"] = gmail
            values["GMAIL_APP_PASSWORD"] = self._ask_secret(
                t("Gmail uygulama şifresi (normal şifren değil): ", "Gmail app password: ")
            ).strip()
        self._say(
            t(
                "Yapay zekâ isteğe bağlı ve ücretlidir. Boş geçersen ilanları kurallar okur, "
                "mektuplar şablondan gelir.",
                "The AI is optional and paid. Without it, rules read the listings and letters use "
                "a template.",
            )
        )
        key = self._ask_secret(t("Claude API anahtarı: ", "Claude API key: ")).strip()
        if key:
            values["ANTHROPIC_API_KEY"] = key
            values["AI_MODE"] = "economy"
        return values


def write_env(path: Path, values: dict[str, str]) -> None:
    """Update only the given keys, and keep every other line as it is."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    left = dict(values)
    for index, line in enumerate(lines):
        name = line.split("=", 1)[0].strip()
        if name in left:
            lines[index] = f"{name}={left.pop(name)}"
    lines += [f"{name}={value}" for name, value in left.items()]
    path.touch()
    owner_only(path)  # before the keys are in it
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def new_code() -> str:
    letters = [secrets.choice(_CODE_LETTERS) for _ in range(8)]
    return f"{''.join(letters[:4])}-{''.join(letters[4:])}"


def wait_for_owner(
    updates: Callable[[int], list[dict[str, Any]]], code: str, minutes: int = _MINUTES_TO_PAIR
) -> str | None:
    """The number of the person who sends this code to the bot in a private chat."""

    def is_code(text: str) -> bool:
        return re.sub(r"[\s-]", "", text).upper() == code.replace("-", "")

    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        for update in updates(10):
            message = update.get("message")
            if (
                message
                and message["chat"]["type"] == "private"
                and is_code(message.get("text", "").removeprefix("/start"))
            ):
                return str(message["chat"]["id"])
    return None


def connect_telegram(home: Path, make_chat: MakeChat, saved_token: str, language: str) -> None:
    """Only this connection. Asks nothing about the profile, Gmail or a paid key."""
    values = Wizard(input, getpass, print, language).telegram(make_chat, saved_token)
    if values:
        _save_keys(home, values)


def _save_keys(home: Path, values: dict[str, str]) -> None:
    env_path, example = home / ".env", home / ".env.example"
    if not env_path.exists() and example.exists():
        shutil.copy2(example, env_path)
    write_env(env_path, values)


def run_wizard(home: Path, make_chat: MakeChat) -> None:
    profile_path = home / "private" / "profile.yaml"
    wizard = Wizard(input, getpass, print)
    if profile_path.exists():
        print(f"{profile_path} zaten var / already exists.")
        if input("Baştan doldurulsun mu? / Fill it in again? [e/h, y/n]: ").lower()[:1] in {
            "e",
            "y",
        }:
            shutil.copy2(profile_path, profile_path.with_suffix(".yaml.bak"))
            _write_profile(profile_path, wizard.profile())
    else:
        _write_profile(profile_path, wizard.profile())
    _save_keys(home, wizard.secrets(make_chat))
    print("\nTamam / Done: internship-agent check")


def _write_profile(path: Path, data: dict[str, Any]) -> None:
    try:
        Profile.model_validate(data)
    except ValidationError as error:
        # Keep the answers: fixing one line beats typing everything again.
        print("Bir şey eksik ya da hatalı, dosyada düzelt / Please fix in the file:")
        print(without_values(error))
    path.parent.mkdir(parents=True, exist_ok=True)
    owner_only(path.parent)
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    path.write_text(text, encoding="utf-8")
    print(f"Kaydedildi / Saved: {path}")
