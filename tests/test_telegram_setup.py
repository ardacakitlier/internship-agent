"""Connecting the bot: the token stays on this computer, and only the owner's account gets in."""

import logging
import re
import sys
from pathlib import Path

import pytest
import yaml

from internship_agent import cli, demo, wizard
from internship_agent.settings import load_settings
from tests_support import BOT_TOKEN, GROUP, OWNER, STRANGER, FakeTelegram

_CODE = re.compile(r"[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}")


@pytest.fixture
def telegram(monkeypatch, tmp_path: Path) -> FakeTelegram:
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "RUN_AT", "SEND_EMAILS"):
        monkeypatch.delenv(name, raising=False)
    fake = FakeTelegram()
    monkeypatch.setattr(cli, "http_client", fake.client)
    monkeypatch.setattr(demo, "_RETRY_SECONDS", 0)
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(tmp_path))
    return fake


@pytest.fixture
def run(monkeypatch, capsys):
    """Runs a command as in the terminal, and returns what the window shows."""

    def start(*arguments: str, token: str = "") -> str:
        monkeypatch.setattr(sys, "argv", ["internship-agent", *arguments])
        monkeypatch.setattr(wizard, "getpass", lambda question="": print(question) or token)
        monkeypatch.setattr("builtins.input", lambda _="": pytest.fail("only the token is asked"))
        try:
            cli.main()
        except SystemExit as stopped:
            print(stopped.code)
        shown = capsys.readouterr()
        return shown.out + shown.err

    return start


def connected(home: Path, owner: object = OWNER, **more: str) -> None:
    values = {"TELEGRAM_BOT_TOKEN": BOT_TOKEN, "TELEGRAM_CHAT_ID": owner, **more}
    lines = [f"{name}={value}" for name, value in values.items()]
    (home / ".env").write_text("\n".join(lines), encoding="utf-8")


def test_the_owner_is_who_sends_the_code_from_this_window(telegram, run, monkeypatch, tmp_path):
    monkeypatch.setattr(wizard, "new_code", lambda: "ABCD-2345")
    telegram.write("/start", STRANGER)
    telegram.write("hello", STRANGER)
    telegram.write("ABCD-2346", STRANGER)
    telegram.write("ABCD-2345", OWNER, GROUP)
    telegram.write("/start", OWNER)
    telegram.write(" abcd 2345 ", OWNER)
    shown = run("telegram", token=f" {BOT_TOKEN} ")
    assert "ABCD-2345" in shown and "@example_test_bot" in shown
    settings = load_settings(tmp_path)
    assert (settings.telegram_token, settings.telegram_chat_id) == (BOT_TOKEN, str(OWNER))
    assert [message["chat_id"] for message in telegram.sent] == [str(OWNER)]


def test_only_the_env_file_ever_holds_the_token(telegram, run, monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(wizard, "new_code", lambda: "ABCD-2345")
    telegram.write("ABCD-2345")
    shown = run("telegram", token=BOT_TOKEN) + run("check") + run("demo", "--telegram")
    assert "TRIAL" in telegram.sent[1]["text"] or "DENEME" in telegram.sent[1]["text"]
    secret = BOT_TOKEN.partition(":")[2]
    assert secret not in shown + caplog.text + str(telegram.sent)
    holding = [
        path.name
        for path in tmp_path.rglob("*")
        if path.is_file() and secret.encode() in path.read_bytes()
    ]
    assert holding == [".env"]


@pytest.mark.parametrize("typed", ["hello", "123:short", BOT_TOKEN + "\x16", BOT_TOKEN + " x"])
def test_something_else_than_a_token_is_not_saved_or_sent(telegram, run, tmp_path, typed):
    shown = run("telegram", token=typed)
    assert "hiçbir şey kaydetmedim" in shown and typed not in shown
    assert not telegram.hosts and not (tmp_path / ".env").exists()


def test_a_token_that_telegram_refuses_is_not_saved(telegram, run, tmp_path):
    telegram.is_known = False
    assert "Unauthorized" in run("telegram", token=BOT_TOKEN)
    assert not (tmp_path / ".env").exists()


@pytest.mark.parametrize("saved_owner", [None, OWNER])
def test_without_the_code_nobody_is_connected(
    telegram, run, monkeypatch, tmp_path, saved_owner
) -> None:
    """The connection of the same bot stays as it was."""
    if saved_owner:
        connected(tmp_path)
    monkeypatch.setattr(wizard, "wait_for_owner", lambda *_: None)
    run("telegram", token="" if saved_owner else BOT_TOKEN)
    settings = load_settings(tmp_path)
    assert settings.telegram_token == BOT_TOKEN
    assert settings.telegram_chat_id == str(saved_owner or "")
    assert telegram.sent == []


def test_waiting_for_the_code_ends(monkeypatch) -> None:
    clock = iter(range(0, 1000, 100))
    monkeypatch.setattr(wizard.time, "monotonic", lambda: next(clock))
    asked = []
    assert wizard.wait_for_owner(lambda seconds: asked.append(seconds) or [], "ABCD-2345") is None
    assert len(asked) == 2


def test_every_code_is_new() -> None:
    codes = {wizard.new_code() for _ in range(200)}
    assert len(codes) == 200 and all(_CODE.fullmatch(code) for code in codes)


@pytest.mark.parametrize("command", [("start",), ("demo", "--telegram")])
@pytest.mark.parametrize("owner", ["", GROUP, "@somebody"])
def test_only_a_person_can_be_the_owner(telegram, run, profile, tmp_path, command, owner) -> None:
    """Everybody in a group could read what the bot writes there."""
    connected(tmp_path, owner)
    (tmp_path / "private").mkdir()
    data = yaml.safe_dump(profile.model_dump(mode="json", exclude_defaults=True))
    (tmp_path / "private" / "profile.yaml").write_text(data, encoding="utf-8")
    assert "internship-agent telegram" in run(*command)
    assert telegram.sent == [] and not telegram.hosts


def test_a_trial_that_telegram_refuses_ends_with_the_reason(telegram, run, tmp_path) -> None:
    connected(tmp_path)
    telegram.is_known = False
    assert run("demo", "--telegram").strip() == "Telegram: sendMessage: Unauthorized"


def test_the_trial_uses_nothing_of_the_student(telegram, run, profile, tmp_path) -> None:
    """Made-up listings, person and CV, in the student's language. Only Telegram is contacted."""
    connected(tmp_path, SEND_EMAILS="true", GMAIL_ADDRESS="me@example.com")
    (tmp_path / "private").mkdir()
    own = profile.model_copy(update={"name": "Real Student", "message_language": "tr"})
    data = yaml.safe_dump(own.model_dump(mode="json", exclude_defaults=True), allow_unicode=True)
    (tmp_path / "private" / "profile.yaml").write_text(data, encoding="utf-8")
    (tmp_path / "private" / "cv.pdf").write_bytes(b"%PDF my own CV")
    before = sorted(tmp_path.rglob("*"))

    def press(name: str):
        """The button of the newest message that has it."""

        def step() -> None:
            shown = [(b, one["message_id"]) for one in telegram.sent for b in _buttons(one)]
            telegram.press(*next(one for one in reversed(shown) if one[0].startswith(f"{name}:")))

        return step

    def prepare() -> None:
        first = next(one for one in telegram.sent if "Made-up Maps" in one["text"])
        telegram.press(_buttons(first)[0])

    telegram.script = [prepare, press("cv"), press("gmail"), press("gmail")]
    shown = run("demo", "--telegram")

    assert telegram.hosts == {"api.telegram.org"}
    assert "DENEME" in telegram.sent[0]["text"] and "Deneme bitti" in telegram.last
    ((chat, name, content),) = telegram.files
    assert (chat, name, content[:4]) == (OWNER, "CV_Alex_Example.pdf", b"%PDF")
    texts = " ".join(one["text"] for one in telegram.sent)
    assert "Real Student" not in texts and "my own CV" not in str(content)
    assert (
        texts.count("Gmail'de taslak yok, hiçbir şey gönderilmedi") == 1
        and "zaten kaydettim" in texts
    )
    assert "1 deneme taslağı kaydedildi, 0 mail gönderildi" in shown
    left = [path for path in sorted(tmp_path.rglob("*")) if path not in before]
    assert [path.name for path in left] == ["run", "bot.lock"], "only the empty file of the lock"
    assert left[1].read_bytes() == b""
    numbers = {int(button.partition(":")[2]) for one in telegram.sent for button in _buttons(one)}
    assert min(numbers) > 1000, "its buttons never name a listing of the real program"


def _buttons(message: dict) -> list[str]:
    rows = message.get("reply_markup", {}).get("inline_keyboard", [])
    return [button["callback_data"] for row in rows for button in row if "url" not in button]
