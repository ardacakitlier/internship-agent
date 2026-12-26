"""The Windows task: what it asks for, and how it is switched on and off. Never on this computer."""

import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

import pytest

from internship_agent import cli, windows_task
from internship_agent.settings import load_settings
from internship_agent.store import Store
from test_setup_and_app import run_cli
from tests_support import BOT_TOKEN, OWNER

WINTER, SUMMER = datetime(2026, 12, 28, 12, 0, tzinfo=UTC), datetime(2027, 6, 28, 12, 0, tzinfo=UTC)
XML = {"": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


class Windows:
    """Keeps tasks as the Task Scheduler does, in this process."""

    def __init__(self) -> None:
        self.tasks: dict[str, str] = {}
        self.calls: list[str] = []
        self.refuses = ""

    def __call__(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        action, _, name, *rest = arguments
        self.calls.append(action)
        done = subprocess.CompletedProcess(arguments, 0, "", "")
        if action == self.refuses:
            return subprocess.CompletedProcess(arguments, 1, "", "ERROR: Access\r\n is denied.\r\n")
        if action == "/Create":
            assert rest[0] == "/XML" and rest[2] == "/F"
            self.tasks[name] = Path(rest[1]).read_text(encoding="utf-16")
        elif name not in self.tasks:
            done.returncode = 1
        elif action == "/Query":
            done.stdout = self.tasks[name]
        elif action == "/Delete":
            del self.tasks[name]
        return done


@pytest.fixture
def windows(monkeypatch, tmp_path: Path) -> Windows:
    it = Windows()
    monkeypatch.setattr(windows_task, "_schtasks", it)
    monkeypatch.setattr(windows_task, "_windows_only", lambda: None)
    monkeypatch.setenv("USERDOMAIN", "LAPTOP")
    monkeypatch.setenv("USERNAME", "alex")
    (tmp_path / "Scripts").mkdir()
    (tmp_path / "Scripts" / "pythonw.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Scripts" / "python.exe"))
    return it


@pytest.fixture
def home(tmp_path: Path, monkeypatch) -> Path:
    for name in ("RUN_AT", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "INTERNSHIP_AGENT_HOME"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "İçerik & dosyalar"
    (home / "private").mkdir(parents=True)
    example = (Path(__file__).parents[1] / "profile.example.yaml").read_text(encoding="utf-8")
    (home / "private" / "profile.yaml").write_text(example, encoding="utf-8")
    keys = f"TELEGRAM_BOT_TOKEN={BOT_TOKEN}\nTELEGRAM_CHAT_ID={OWNER}\n"
    (home / ".env").write_text(keys, encoding="utf-8")
    return home


def _values(xml: bytes | str) -> dict[str, str]:
    task = ElementTree.fromstring(xml)
    found: dict[str, str] = {}
    for part in ("Triggers/TimeTrigger", "Triggers/LogonTrigger", "Principals", "Settings"):
        for one in task.find(part, XML).iter():
            found[f"{part}/{one.tag.partition('}')[2]}"] = (one.text or "").strip()
    for one in task.find("Actions/Exec", XML):
        found[one.tag.partition("}")[2]] = one.text or ""
    return found


def _definition(now: datetime, run_at: str = "08:00") -> dict[str, str]:
    python, home = Path("C:/In ternOS/pythonw.exe"), Path("C:/In ternOS")
    return _values(windows_task.definition(python, home, run_at, now, "LAPTOP\\alex"))


def test_the_task_needs_no_administrator_and_stays_out_of_the_way() -> None:
    task = _definition(WINTER)
    assert task["Principals/RunLevel"] == "LeastPrivilege"
    assert task["Principals/LogonType"] == "InteractiveToken", "no password is stored"
    # Windows lets only an administrator make a task that starts when anybody signs in.
    assert task["Principals/UserId"] == task["Triggers/LogonTrigger/UserId"] == "LAPTOP\\alex"
    assert task["Settings/MultipleInstancesPolicy"] == "IgnoreNew"
    assert task["Settings/WakeToRun"] == "false", "it does not wake the computer at night"
    assert task["Settings/ExecutionTimeLimit"] == "PT30M"
    assert task["Settings/StopIfGoingOnBatteries"] == "false"
    assert Path(task["Command"]).name == "pythonw.exe", "the Python without a window"
    assert task["Arguments"] == "-m internship_agent.daily"


def test_the_task_comes_back_every_half_hour_and_after_signing_in() -> None:
    task = _definition(WINTER)
    assert task["Triggers/TimeTrigger/Interval"] == "PT30M"
    assert "Triggers/TimeTrigger/Duration" not in task, "for ever"
    assert task["Triggers/LogonTrigger/Delay"] == "PT1M"
    assert task["Settings/StartWhenAvailable"] == "true"


@pytest.mark.parametrize(
    ("now", "zone", "run_at", "start"),
    [
        (WINTER, "Europe/Warsaw", "08:00", "2026-12-28T08:00:00"),
        (SUMMER, "Europe/Warsaw", "08:10", "2027-06-28T08:10:00"),
        (WINTER, "UTC", "08:00", "2026-12-28T07:00:00"),
        (SUMMER, "UTC", "08:00", "2027-06-28T06:00:00"),
        (WINTER, "Asia/Kolkata", "08:00", "2026-12-28T12:30:00"),
    ],
)
def test_the_first_start_is_in_step_with_poland(now, zone, run_at, start) -> None:
    from zoneinfo import ZoneInfo

    task = _definition(now.astimezone(ZoneInfo(zone)), run_at)
    assert task["Triggers/TimeTrigger/StartBoundary"] == start


def test_on_and_off(windows, home, capsys) -> None:
    settings = load_settings(home)
    cli.daily(settings, "on")
    (xml,) = windows.tasks.values()
    assert _values(xml)["WorkingDirectory"] == str(home.resolve())
    assert "daily run is on" in capsys.readouterr().out
    cli.daily(settings, "on")
    assert len(windows.tasks) == 1, "never two of them"
    cli.daily(settings, "off")
    assert windows.tasks == {}
    assert windows.calls[-2:] == ["/End", "/Delete"], "also one that runs right now"
    assert "Switched off" in capsys.readouterr().out
    cli.daily(settings, "off")
    assert "Was off already" in capsys.readouterr().out


def test_nothing_starts_only_because_it_is_switched_on(windows, home) -> None:
    """Windows makes the first start. The command itself neither searches nor writes."""
    cli.daily(load_settings(home), "on")
    assert "/Run" not in windows.calls
    assert not (home / "private" / "agent.db").exists()


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("RUN_AT=off", "RUN_AT=off"),
        ("TELEGRAM_CHAT_ID=", "Telegram"),
        ("TELEGRAM_CHAT_ID=-100123", "not a person"),
    ],
)
def test_it_is_not_switched_on_before_everything_is_ready(windows, home, line, said) -> None:
    with (home / ".env").open("a", encoding="utf-8") as file:
        file.write(line + "\n")
    with pytest.raises(cli.SetupProblem, match=said):
        cli.daily(load_settings(home), "on")
    assert windows.tasks == {}


def test_without_a_profile_it_stays_off(windows, home) -> None:
    (home / "private" / "profile.yaml").unlink()
    with pytest.raises(cli.SetupProblem, match="setup"):
        cli.daily(load_settings(home), "on")
    assert windows.calls == []


@pytest.mark.parametrize("action", ["/Create", "/Delete"])
def test_a_refusal_of_windows_is_shown(windows, home, action) -> None:
    settings = load_settings(home)
    if action == "/Delete":
        cli.daily(settings, "on")
    windows.refuses = action
    with pytest.raises(cli.SetupProblem, match=r"ERROR: Access is denied\."):
        cli.daily(settings, "on" if action == "/Create" else "off")


def test_the_state_comes_from_windows_itself(windows, home, capsys) -> None:
    settings = load_settings(home)
    cli.daily(settings, "status")
    assert "is off" in capsys.readouterr().out
    cli.daily(settings, "on")
    name = windows_task.NAME
    windows.tasks[name] = windows.tasks[name].replace(
        "<StartWhenAvailable>true</StartWhenAvailable><Enabled>true<",
        "<StartWhenAvailable>true</StartWhenAvailable><Enabled>false<",
    )
    capsys.readouterr()
    cli.daily(settings, "status")
    assert "Paused in Windows" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("day", "is_done", "said"),
    [
        ('"tries": 0', False, "no search yet"),
        ('"tries": 2', False, "nothing could be read"),
        ('"tries": 1, "search": 4', False, "the message is waiting"),
        ('"tries": 1, "search": 4, "told": 3', True, "done, 3 "),
    ],
)
def test_the_status_says_how_far_today_is(windows, home, capsys, day, is_done, said) -> None:
    settings = load_settings(home)
    today = datetime.now(windows_task.WARSAW).date().isoformat()
    store = Store(settings.database)
    store.set_meta("daily_run", f'{{"day": "{today}", {day}}}')
    if is_done:
        store.set_meta("last_run", today)
    store.close()
    cli.daily(settings, "status")
    assert said in capsys.readouterr().out


def test_the_status_says_that_it_has_not_run_for_days(windows, home, capsys) -> None:
    settings = load_settings(home)
    store = Store(settings.database)
    store.set_meta("last_run", "2026-12-01")
    store.close()
    cli.daily(settings, "status")
    said = capsys.readouterr().out
    assert "Last run that finished: 01.12.2026" in said and "daily.log" in said


def test_the_status_names_a_broken_profile(windows, home, capsys) -> None:
    (home / "private" / "profile.yaml").write_text("name: [Alex", encoding="utf-8")
    Store(home / "private" / "agent.db").close()
    cli.daily(load_settings(home), "status")
    said = capsys.readouterr().out
    assert "This keeps it from running" in said and "profile.yaml" in said and "Alex" not in said


def test_other_systems_are_told_where_to_look(monkeypatch, home) -> None:
    monkeypatch.setattr(windows_task.sys, "platform", "linux")
    with pytest.raises(cli.SetupProblem, match=r"docs/running\.md"):
        cli.daily(load_settings(home), "status")


def test_the_command_explains_what_is_missing(tmp_path: Path) -> None:
    """The real command, in an empty folder: it ends before Windows is asked for anything."""
    done = run_cli("daily", "on", home=tmp_path)
    assert done.returncode == 1
    assert "internship-agent setup" in done.stderr and "Traceback" not in done.stderr
