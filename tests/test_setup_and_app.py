import logging
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from internship_agent.profile import Profile
from internship_agent.telegram import TelegramChat
from internship_agent.wizard import Wizard, write_env
from tests_support import ANSWERS


def test_wizard_repeats_bad_answers_and_builds_a_valid_profile() -> None:
    answers = iter(ANSWERS)
    said: list[str] = []
    data = Wizard(lambda _: next(answers), lambda _: "", said.append).profile()
    profile = Profile.model_validate(data)
    assert next(answers, None) is None, "every answer was used"
    assert profile.education.year == 3
    assert profile.languages == {"en": "B2", "pl": "A2", "tr": "C2"}
    assert profile.skill_levels == {"Python": "intermediate", "JavaScript": "beginner"}
    assert (profile.home.lat, profile.max_commute_minutes) == (52.2297, 60)
    assert profile.campus and profile.campus.point == (52.2560, 20.9890)
    assert [b.label for b in profile.weekly_busy["tue"]] == ["ders", "spor"]
    assert "Bir sayı yaz." in said


def test_wizard_secrets_skip_empty_ones() -> None:
    plain, hidden, said = iter(["my-id"]), iter(["", "abcd", ""]), []
    wizard = Wizard(lambda _: next(plain), lambda _: next(hidden), said.append)

    def no_chat(*_: str) -> TelegramChat:
        raise AssertionError("without a token there is nothing to connect")

    assert wizard.secrets(no_chat) == {
        "ADZUNA_APP_ID": "my-id",
        "ADZUNA_APP_KEY": "abcd",
    }
    assert "internship-agent gmail on" in " ".join(said), "no password is asked for"


def test_env_file_keeps_other_lines(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("# note\nRUN_AT=09:00\nADZUNA_APP_ID=\n", encoding="utf-8")
    write_env(path, {"ADZUNA_APP_ID": "abc", "GMAIL_ADDRESS": "a@example.com"})
    assert path.read_text(encoding="utf-8").splitlines() == [
        "# note",
        "RUN_AT=09:00",
        "ADZUNA_APP_ID=abc",
        "GMAIL_ADDRESS=a@example.com",
    ]


def run_cli(*args: str, home: Path) -> subprocess.CompletedProcess[str]:
    source = Path(__file__).parents[1] / "src"
    env = {**os.environ, "PYTHONPATH": str(source), "INTERNSHIP_AGENT_HOME": str(home)}
    env.pop("PYTHONUTF8", None)
    code = "from internship_agent.cli import main; main()"
    return subprocess.run(
        [sys.executable, "-c", code, *args],
        env=env, capture_output=True, encoding="utf-8", timeout=60, check=False,
    )  # fmt: skip


def test_demo_runs_offline(tmp_path: Path) -> None:
    done = run_cli("demo", home=tmp_path)
    assert done.returncode == 0, done.stderr
    assert "How to apply: by email." in done.stdout
    assert "To: empty. InternOS never fills in a recipient." in done.stdout
    assert "jobs@made-up-maps.example" not in done.stdout
    assert "there is no draft in Gmail" in done.stdout
    assert "invitation to an interview" in done.stdout
    assert "Senior Python Developer" not in done.stdout


def test_missing_profile_is_explained(tmp_path: Path) -> None:
    done = run_cli("start", home=tmp_path)
    assert done.returncode == 1
    assert "internship-agent setup" in done.stderr
    assert "Traceback" not in done.stderr


@pytest.mark.parametrize(
    ("name", "data", "said"),
    [
        (".env", "GMAIL_ADDRESS=ı".encode("cp1254"), "UTF-8"),
        ("private/profile.yaml", "name: Şule".encode("cp1254"), "UTF-8"),
        ("private/agent.db", b"not a database, but some other text", "cannot be used"),
    ],
)
def test_a_damaged_file_is_explained(tmp_path: Path, name: str, data: bytes, said: str) -> None:
    (tmp_path / "private").mkdir()
    example = Path(__file__).parents[1] / "profile.example.yaml"
    shutil.copy(example, tmp_path / "private" / "profile.yaml")
    (tmp_path / name).write_bytes(data)
    done = run_cli("usage", home=tmp_path)
    assert done.returncode == 1
    assert said in done.stderr and "Traceback" not in done.stderr


def test_a_file_that_cannot_be_written_is_explained(tmp_path: Path) -> None:
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "file").write_text("x", encoding="utf-8")
    done = run_cli("backup", str(tmp_path / "file" / "mine.zip"), home=tmp_path)
    assert done.returncode == 1
    assert "file" in done.stderr and "Traceback" not in done.stderr


@pytest.mark.skipif(os.name != "posix", reason="Windows ends a program without telling it")
def test_a_shutdown_ends_the_program_properly(tmp_path: Path) -> None:
    code = (
        "import os, signal, sys; from internship_agent import cli;"
        "cli._COMMANDS['usage'] = (lambda _: os.kill(os.getpid(), signal.SIGTERM), '');"
        "sys.argv = ['x', 'usage']; cli.main(); print('done')"
    )
    env = os.environ | {"PYTHONPATH": str(Path(__file__).parents[1] / "src")}
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert (done.returncode, done.stdout.split()) == (0, ["done"]), done.stderr


@pytest.mark.skipif(os.name != "posix", reason="Windows protects the folders of a user itself")
def test_other_accounts_cannot_read_the_keys(tmp_path: Path) -> None:
    write_env(tmp_path / ".env", {"TELEGRAM_BOT_TOKEN": "1:x"})
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600


def test_http_library_does_not_log_addresses_with_keys(monkeypatch, tmp_path: Path) -> None:
    from internship_agent import cli

    monkeypatch.setattr(sys, "argv", ["internship-agent", "demo"])
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(tmp_path))
    cli.main()
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)
