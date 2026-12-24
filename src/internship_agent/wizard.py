"""First-time setup: asks questions in the terminal and writes private/profile.yaml and .env."""

import re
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

Ask = Callable[[str], str]
FindChat = Callable[[str], str | None]

_DAYS = {
    "tr": ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"),
}
_SKILL_LEVELS: dict[str, SkillLevel] = {"1": "beginner", "2": "intermediate", "3": "advanced"}
_COORDINATES = re.compile(r"^\s*(-?\d{1,2}\.\d+)\s*[,; ]\s*(-?\d{1,3}\.\d+)\s*$")


class Wizard:
    def __init__(self, ask: Ask, ask_secret: Ask, say: Callable[[str], None]) -> None:
        self._ask = ask
        self._ask_secret = ask_secret
        self._say = say
        self._lang = "tr"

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

    def secrets(self, find_chat: FindChat) -> dict[str, str]:
        t = self._t
        values: dict[str, str] = {}
        self._say(
            t(
                "\nŞimdi anahtarlar. Yazdıkların ekranda görünmez ve yalnızca bu bilgisayardaki "
                ".env dosyasına yazılır. Olmayanı boş geç, sonra ekleyebilirsin.",
                "\nNow the keys. What you type is hidden and only goes into the .env file on this "
                "computer. Leave out what you do not have, you can add it later.",
            )
        )
        token = self._ask_secret(t("Telegram bot anahtarı (@BotFather): ", "Telegram bot token: "))
        if token := token.strip():
            values["TELEGRAM_BOT_TOKEN"] = token
            self._say(
                t(
                    "Şimdi Telegram'da kendi botunu aç ve ona 'merhaba' yaz. Bekliyorum…",
                    "Now open your bot in Telegram and send it 'hello'. Waiting…",
                )
            )
            if chat_id := find_chat(token):
                values["TELEGRAM_CHAT_ID"] = chat_id
                self._say(t("Telegram bağlandı.", "Telegram connected."))
            else:
                self._say(
                    t(
                        "Mesaj gelmedi. Anahtarı kontrol edip setup'ı tekrar çalıştır.",
                        "No message arrived. Check the token and run setup again.",
                    )
                )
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


def wait_for_chat(updates: Callable[[int], list[dict[str, Any]]], minutes: int = 2) -> str | None:
    """The chat id of the first person who writes to the new bot."""
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        for update in updates(10):
            message = update.get("message")
            if message and message["chat"]["type"] == "private":
                return str(message["chat"]["id"])
    return None


def run_wizard(home: Path, find_chat: FindChat) -> None:
    profile_path = home / "private" / "profile.yaml"
    env_path = home / ".env"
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
    example = home / ".env.example"
    if not env_path.exists() and example.exists():
        shutil.copy2(example, env_path)
    write_env(env_path, wizard.secrets(find_chat))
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
