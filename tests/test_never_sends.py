"""InternOS has no way to send an email: not in its code, not in its settings, not in any flow.
`test_no_recipient.py` has the other half: no draft says to whom it goes.

`test_gmail.py` checks the web client, and `test_telegram_approval.py` every button.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

import internship_agent
from fake_google import FakeGoogle, signed_in
from internship_agent.app import build_drafts
from internship_agent.drafts import FileDrafts
from internship_agent.gmail import GmailDrafts
from internship_agent.google_account import SCOPE

SOURCE = Path(internship_agent.__file__).parent
MODULES = sorted(SOURCE.rglob("*.py"))
SENDERS = {"smtplib", "smtpd", "aiosmtplib", "googleapiclient", "yagmail", "sendgrid", "mailjet"}


def names_of(tree: ast.AST) -> set[str]:
    """Every library that a module names, wherever the import stands."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name.partition(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.add(node.module.partition(".")[0])
    return found


def texts_of(tree: ast.AST) -> list[str]:
    """Every text in the code, without the documentation strings."""
    documentation = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
    }
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in documentation
    ]


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.relative_to(SOURCE).as_posix())
def test_no_module_can_send_an_email(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert not names_of(tree) & SENDERS
    for text in texts_of(tree):
        assert not re.search(r"(messages|drafts)(/|\.)send|/upload/gmail|batch/gmail", text), text
        assert not re.search(r"smtp\.|auth/gmail\.(send|modify|insert)|//mail\.google\.com/$", text)


def test_the_program_uses_only_libraries_that_are_known_here() -> None:
    """A new one could send. Whoever adds one has to look at this list, and at that question."""
    ours = {
        name
        for path in MODULES
        for name in names_of(ast.parse(path.read_text(encoding="utf-8")))
        if name not in sys.stdlib_module_names and name != "internship_agent"
    }
    assert ours == {
        "anthropic", "dotenv", "fastapi", "fpdf", "httpx", "icalendar", "pydantic",
        "pypdf", "recurring_ical_events", "starlette", "uvicorn", "yaml",
    }  # fmt: skip


def test_only_one_module_creates_drafts_and_only_two_talk_to_google() -> None:
    """All of it goes through `drafting_client`, whose list has no address for sending."""
    with_client = [
        path.name for path in MODULES if "drafting_client" in path.read_text(encoding="utf-8")
    ]
    assert with_client == ["gmail.py", "google_account.py", "web.py"]
    with_google = [
        path.name
        for path in MODULES
        if re.search(r"googleapis\\?\.com", " ".join(texts_of(ast.parse(path.read_text("utf-8")))))
    ]
    assert with_google == ["gmail.py", "google_account.py", "web.py"]


def test_the_permission_is_the_one_for_drafts() -> None:
    assert SCOPE == "https://www.googleapis.com/auth/gmail.compose"


@pytest.mark.parametrize("value", ["true", "TRUE", "1", "yes", "false", "nonsense", ""])
def test_the_old_setting_has_no_effect(make_settings, value: str) -> None:
    """Older versions sent with `SEND_EMAILS=true`, and it can still stand in somebody's .env."""
    settings = make_settings(
        SEND_EMAILS=value, GMAIL_ADDRESS="alex@example.com", GMAIL_APP_PASSWORD="x"
    )
    assert not hasattr(settings, "send_emails")
    assert isinstance(build_drafts(settings), FileDrafts)
    signed_in(settings.gmail.folder.parent)
    assert isinstance(build_drafts(settings), GmailDrafts)


def test_the_box_for_drafts_has_no_other_method() -> None:
    for box in (GmailDrafts, FileDrafts):
        assert {name for name in vars(box) if not name.startswith("_")} == {"is_test", "create"}


def test_nothing_is_sent_when_a_whole_day_runs(tmp_path) -> None:
    """The demo goes through every step, in a process where no mail server can be reached."""
    script = """
import smtplib, sys
def refuse(*_, **__):
    raise AssertionError("a mail server was asked for")
smtplib.SMTP.__init__ = smtplib.SMTP_SSL.__init__ = refuse
del sys.modules["smtplib"]
sys.argv = ["internship-agent", "demo"]
from internship_agent.cli import main
main()
assert "smtplib" not in sys.modules, "nothing in the program needs it"
"""
    environment = {"SEND_EMAILS": "true", "GMAIL_APP_PASSWORD": "x", "PYTHONUTF8": "1"}
    done = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path, env=_environment() | environment, capture_output=True, text=True,
        encoding="utf-8", check=False, timeout=120,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    assert "To: empty" in done.stdout


def _environment() -> dict[str, str]:
    import os

    return {**os.environ, "PYTHONPATH": str(SOURCE.parent)}


def test_the_pretend_google_notices_a_program_that_sends() -> None:
    """Otherwise the other tests would prove nothing."""
    import httpx

    google = FakeGoogle()
    unguarded = httpx.Client(transport=httpx.MockTransport(google._answer))
    with pytest.raises(AssertionError, match="SENDING"):
        unguarded.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send")
