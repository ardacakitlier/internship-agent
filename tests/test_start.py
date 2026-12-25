"""The daily program from start to finish, against a pretend Telegram."""

import json
from pathlib import Path

import httpx
import pytest
import yaml

from internship_agent import app as app_module
from internship_agent import wizard
from internship_agent.app import App, serve
from internship_agent.drafts import FileDrafts
from internship_agent.models import Letter
from internship_agent.profile import load_profile
from internship_agent.settings import load_settings
from internship_agent.telegram import TelegramChat, TelegramError
from internship_agent.texts import Texts
from tests_support import ANSWERS, BOT_TOKEN, OWNER, FakeTelegram


class PretendTelegram:
    """Presses the first button of every message, then stops the program."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.pressed: list[str] = []
        self.waiting: list[dict] = []
        self.updates = 0
        self.outage = True

    def write(self, text: str) -> None:
        self.updates += 1
        message = {"message_id": 1, "chat": {"id": 42}, "from": {"id": 42}, "text": text}
        self.waiting.append({"update_id": self.updates, "message": message})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.telegram.org":
            return httpx.Response(503)  # no timetable today
        method = request.url.path.rsplit("/", 1)[1]
        body = json.loads(request.content)
        if method == "getUpdates":
            if self.outage:
                self.outage = False
                return httpx.Response(502, text="bad gateway")
            if not self.waiting:
                raise KeyboardInterrupt
            batch, self.waiting = self.waiting, []
            return httpx.Response(200, json={"ok": True, "result": batch})
        if method == "sendMessage":
            self.sent.append(body["text"])
            self._press(body, message_id=len(self.sent))
            result: object = {"message_id": len(self.sent)}
        else:
            result = True
        return httpx.Response(200, json={"ok": True, "result": result})

    def _press(self, body: dict, message_id: int) -> None:
        rows = body.get("reply_markup", {}).get("inline_keyboard", [])
        actions = [b["callback_data"] for row in rows for b in row if "callback_data" in b]
        actions = [action for action in actions if not action.startswith("cv:")]  # changes nothing
        # "Change" leads back to the question before it, for ever.
        if actions and not actions[0].startswith("track:"):
            self.updates += 1
            self.pressed.append(actions[0])
            message = {"message_id": message_id, "chat": {"id": 42}}
            query = {"id": "q", "from": {"id": 42}, "data": actions[0], "message": message}
            self.waiting.append({"update_id": self.updates, "callback_query": query})


class OneJob:
    name = "fake"

    def __init__(self, job) -> None:
        self.job = job

    def fetch(self, wanted):
        return [self.job]


def with_address(make_job):
    text = "Python and SQL. Send your CV to jobs@acme.example"
    return make_job(source="greenhouse", description=text)


@pytest.fixture
def drafts(tmp_path: Path) -> FileDrafts:
    """Nobody has connected Gmail."""
    return FileDrafts(tmp_path / "private" / "outbox")


def test_a_whole_day(tmp_path: Path, monkeypatch, profile, make_job, store, cv, drafts) -> None:
    """The daily search tells of the listing. Only the student's own search brings the buttons."""
    monkeypatch.setattr(app_module, "build_sources", lambda *_: [OneJob(with_address(make_job))])
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    monkeypatch.setenv("USE_CLAUDE", "false")
    telegram = PretendTelegram()
    client = httpx.Client(transport=httpx.MockTransport(telegram))
    chat = TelegramChat(client, "1:token", "42")
    app = App(load_settings(tmp_path), profile, client, store, chat, cv, drafts)

    with pytest.raises(KeyboardInterrupt):
        serve(app, chat, run_at="00:00")
    assert telegram.pressed == [] and store.draft(1) is None
    assert sum("Python Intern</b>" in text for text in telegram.sent) == 1, "one search a day"
    assert store.get_meta("last_run")

    telegram.write("/search")
    with pytest.raises(KeyboardInterrupt):
        serve(app, chat, run_at="00:00")
    assert telegram.pressed == ["apply:1", "gmail:1"]
    assert len(list((tmp_path / "private" / "outbox").glob("*.eml"))) == 1


def test_an_interrupted_draft_is_asked_about_when_the_program_starts(
    tmp_path: Path, monkeypatch, profile, make_job, store, cv, drafts
) -> None:
    monkeypatch.setattr(app_module, "build_sources", lambda *_: [])
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    monkeypatch.setenv("USE_CLAUDE", "false")
    store.add_job(make_job())
    store.set_status(1, "offered")
    store.save_draft(1, "jobs@example.com", Letter(subject="Hello", body="Text"), "hash")
    store.set_draft_status(1, "creating")
    telegram = PretendTelegram()
    client = httpx.Client(transport=httpx.MockTransport(telegram))
    chat = TelegramChat(client, "1:token", "42")

    with pytest.raises(KeyboardInterrupt):
        serve(App(load_settings(tmp_path), profile, client, store, chat, cv, drafts), chat, "00:00")

    assert telegram.pressed == ["indrafts:1", "manual:1"], "asked once, and none was created"
    assert store.job(1).status == "applied"


def test_an_unexpected_problem_does_not_end_the_program(
    tmp_path: Path, monkeypatch, caplog, profile, make_job, store, cv, drafts
) -> None:
    """The first press fails while a draft could be on its way, and so does every reminder."""
    monkeypatch.setattr(app_module, "build_sources", lambda *_: [OneJob(with_address(make_job))])
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    monkeypatch.setenv("USE_CLAUDE", "false")
    telegram = PretendTelegram()
    client = httpx.Client(transport=httpx.MockTransport(telegram))
    chat = TelegramChat(client, "1:token", "42")
    app = App(load_settings(tmp_path), profile, client, store, chat, cv, drafts)
    handle, handled = app.bot.handle, []

    def fail_once(event) -> None:
        handled.extend([event.action] if event.action else [])
        if len(handled) == 1:
            store.save_draft(1, "jobs@example.com", Letter(subject="Hi", body="Text"), "hash")
            store.set_draft_status(1, "creating")
            raise ValueError("private text of an email")
        handle(event)

    def remind(_) -> None:
        raise RuntimeError("private text of an interview")

    monkeypatch.setattr(app.bot, "handle", fail_once)
    monkeypatch.setattr(app.bot.planner, "remind", remind)
    telegram.write("/search")
    with pytest.raises(KeyboardInterrupt):
        serve(app, chat, run_at="00:00")

    assert telegram.pressed == ["apply:1", "indrafts:1", "manual:1"], "asked whether it is there"
    assert store.job(1).status == "applied"
    told = Texts(profile.message_language)("unexpected")
    assert telegram.sent.count(told) == 1, "once a day is enough"
    assert "ValueError at" in caplog.text and "private text" not in caplog.text


def test_a_failure_loses_no_other_press_and_no_poll(
    tmp_path: Path, monkeypatch, profile, make_job, store, cv, drafts
) -> None:
    """Telegram gives several presses at once. The first one fails, and so does every question."""
    monkeypatch.setattr(app_module, "build_sources", lambda *_: [])
    monkeypatch.setattr(app_module, "_RETRY_SECONDS", 0)
    monkeypatch.setenv("USE_CLAUDE", "false")
    telegram = PretendTelegram()
    telegram.outage = False
    for number in (1, 2, 3):
        query = {"id": "q", "data": f"skip:{number}", "message": {"message_id": number}}
        query["message"]["chat"] = query["from"] = {"id": 42}
        telegram.waiting.append({"update_id": number, "callback_query": query})
    client = httpx.Client(transport=httpx.MockTransport(telegram))
    chat = TelegramChat(client, "1:token", "42")
    app = App(load_settings(tmp_path), profile, client, store, chat, cv, drafts)
    handled, asked = [], []

    def handle(event) -> None:
        handled.append(event.action)
        if len(handled) == 1:
            raise ValueError

    def ask() -> None:
        asked.append(1)
        if len(asked) > 8:
            raise KeyboardInterrupt  # It asks for ever, and never listens.
        raise TelegramError("Bad Request")

    monkeypatch.setattr(app.bot, "handle", handle)
    monkeypatch.setattr(app.bot, "ask_about_unclear", ask)
    with pytest.raises(KeyboardInterrupt):
        serve(app, chat, run_at="23:59")

    assert handled == ["skip:1", "skip:2", "skip:3"]
    assert len(asked) == 1, "and again a minute later"


def test_setup_writes_both_files(tmp_path: Path, monkeypatch) -> None:
    answers = iter([*ANSWERS, "", ""])
    hidden = iter([BOT_TOKEN, ""])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(wizard, "getpass", lambda _="": next(hidden))
    (tmp_path / ".env.example").write_text("# help\nTELEGRAM_BOT_TOKEN=\n", encoding="utf-8")

    telegram = FakeTelegram()
    monkeypatch.setattr(wizard, "new_code", lambda: "ABCD-2345")
    telegram.write("abcd-2345")

    def make_chat(token: str, owner: str) -> TelegramChat:
        return TelegramChat(telegram.client(), token, owner)

    wizard.run_wizard(tmp_path, make_chat)

    assert load_profile(tmp_path / "private" / "profile.yaml").name == "Ada Örnek"
    settings = load_settings(tmp_path)
    assert (settings.telegram_token, settings.telegram_chat_id) == (BOT_TOKEN, str(OWNER))

    # A second run keeps the old profile unless asked, and backs it up when replaced.
    again = iter(["e", *ANSWERS, "", ""])
    hidden = iter(["", ""])
    monkeypatch.setattr("builtins.input", lambda _="": next(again))
    wizard.run_wizard(tmp_path, make_chat)
    backup = tmp_path / "private" / "profile.yaml.bak"
    assert yaml.safe_load(backup.read_text(encoding="utf-8"))["name"] == "Ada Örnek"
    assert load_settings(tmp_path).telegram_token == BOT_TOKEN, "an empty answer keeps the key"
