"""Signing in to Google: no password, one narrow permission, only the student's own account."""

import base64
import hashlib
import json
import logging
import socket
import threading
from contextlib import suppress
from functools import partial
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from fake_google import ACCESS, CLIENT, CODE, REFRESH, FakeGoogle, signed_in
from internship_agent import cli
from internship_agent.app import build_drafts
from internship_agent.gmail import GmailDrafts
from internship_agent.google_account import (
    SCOPE,
    AccountError,
    check_account,
    sign_in,
    sign_out,
)
from internship_agent.settings import AccountFiles, load_settings

ME = "alex@example.com"
SECRETS = (CLIENT["client_secret"], REFRESH, ACCESS, CODE)


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def files(tmp_path) -> AccountFiles:
    """The student has put Google's file into the folder, and has not signed in yet."""
    files = signed_in(tmp_path)
    files.token.unlink()
    return files


class Browser:
    """Opens Google's page, and comes back from it as `answers` say, one after the other."""

    def __init__(self, *answers: dict[str, str]) -> None:
        self._answers = answers or ({"code": CODE},)
        self.question: dict[str, str] = {}
        self.address = ""
        self.seen: list[httpx.Response] = []
        self._thread: threading.Thread | None = None

    def __call__(self, page: str) -> None:
        self.address = page
        self.question = {name: values[0] for name, values in parse_qs(urlsplit(page).query).items()}
        self._thread = threading.Thread(target=self._come_back, daemon=True)
        self._thread.start()

    def _come_back(self) -> None:
        for answer in self._answers:
            given = {"state": self.question["state"]} | answer
            with suppress(httpx.HTTPError):  # The program can be done already.
                self.seen.append(httpx.get(self.question["redirect_uri"], params=given, timeout=5))

    def wait(self) -> None:
        assert self._thread
        self._thread.join(5)


def test_signing_in_keeps_one_key(google, files, caplog, capsys) -> None:
    caplog.set_level(logging.DEBUG, "internship_agent")
    browser = Browser()
    sign_in(files, "Alex@Example.com", browser, google.connect)
    browser.wait()
    assert json.loads(files.token.read_text()) == {"refresh_token": REFRESH}
    assert google.asked == ["token", "profile"] and google.drafts == []
    check_account(files, ME, google.connect)
    google.account = "old@example.com"
    with pytest.raises(AccountError) as error:
        check_account(files, ME, google.connect)
    assert error.value.problem == "other_account" and "old@" not in str(error.value)
    shown = capsys.readouterr()
    for secret in SECRETS:
        assert secret not in shown.out + shown.err + caplog.text + browser.seen[0].text


def test_google_is_asked_for_drafts_only(google, files) -> None:
    browser = Browser()
    sign_in(files, ME, browser, google.connect)
    assert browser.address.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    question = browser.question
    assert question["scope"] == SCOPE == "https://www.googleapis.com/auth/gmail.compose"
    assert CLIENT["client_secret"] not in browser.address
    back = urlsplit(question["redirect_uri"])
    assert (back.scheme, back.hostname) == ("http", "127.0.0.1"), "only this computer"
    # The code alone is worth nothing: who exchanges it has to know what was hashed.
    form = google.forms[0]
    digest = hashlib.sha256(form["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == question["code_challenge"]
    assert question["code_challenge_method"] == "S256" and len(form["code_verifier"]) >= 43
    assert form["code"] == CODE and form["redirect_uri"] == question["redirect_uri"]


def test_every_sign_in_has_its_own_state(google, files) -> None:
    first, second = Browser(), Browser()
    sign_in(files, ME, first, google.connect)
    sign_in(files, ME, second, google.connect)
    assert first.question["state"] != second.question["state"]
    assert first.question["code_challenge"] != second.question["code_challenge"]


def test_an_answer_that_is_not_from_google_is_ignored(google, files) -> None:
    """Any page in the browser can open an address on this computer."""
    browser = Browser(
        {"state": "", "code": "planted"}, {"state": "ü", "code": "planted"}, {"code": CODE}
    )
    sign_in(files, ME, browser, google.connect)
    browser.wait()
    assert [answer.status_code for answer in browser.seen] == [404, 404, 200]
    assert google.forms[0]["code"] == CODE


def test_a_connection_that_says_nothing_does_not_hold_it_up(google, files) -> None:
    """Browsers open one in advance, and the program answers one at a time."""

    class Hasty(Browser):
        def _come_back(self) -> None:
            port = urlsplit(self.question["redirect_uri"]).port
            with socket.create_connection(("127.0.0.1", port)):
                super()._come_back()

    browser = Hasty()
    sign_in(files, ME, browser, google.connect)
    browser.wait()
    assert [answer.status_code for answer in browser.seen] == [200] and files.token.exists()


def test_nobody_else_can_reach_the_waiting_program(google, files) -> None:
    found = []

    def look(page: str) -> None:
        port = urlsplit(parse_qs(urlsplit(page).query)["redirect_uri"][0]).port
        for *_, address in socket.getaddrinfo(socket.gethostname(), port, socket.AF_INET):
            if not address[0].startswith("127."):
                with suppress(OSError), socket.create_connection(address, 0.3):
                    found.append(address)

    with pytest.raises(AccountError):
        sign_in(files, ME, look, google.connect, seconds=0)
    assert found == []


@pytest.mark.parametrize("answer", [{"error": "access_denied"}, {"code": ""}])
def test_a_no_is_a_no(google, files, answer) -> None:
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, Browser(answer), google.connect)
    assert error.value.problem == "denied"
    assert google.asked == [] and not files.token.exists()


def test_the_program_does_not_wait_for_ever(google, files) -> None:
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, lambda page: None, google.connect, seconds=0)
    assert error.value.problem == "timeout" and not files.token.exists()


def test_another_account_is_refused_and_forgotten(google, files) -> None:
    google.account = "somebody@example.com"
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, Browser(), google.connect)
    assert error.value.problem == "other_account"
    assert "somebody" not in str(error.value)
    assert google.revoked == [REFRESH] and not files.token.exists()


@pytest.mark.parametrize(
    "scope",
    [
        "",
        "https://mail.google.com/",
        f"{SCOPE} https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.modify",
    ],
)
def test_any_other_permission_is_given_back(google, files, scope: str) -> None:
    google.scope = scope
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, Browser(), google.connect)
    assert error.value.problem == "permission"
    assert google.revoked == [REFRESH] and not files.token.exists()


def test_a_key_that_does_not_last_is_given_back(google, files) -> None:
    answer = {"access_token": ACCESS, "scope": SCOPE}
    google.instead["token"] = httpx.Response(200, json=answer)
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, Browser(), google.connect)
    assert error.value.problem == "answer" and google.revoked == [ACCESS]


@pytest.mark.parametrize(
    ("place", "answer", "problem"),
    [
        ("token", httpx.ConnectError("offline"), "connection"),
        ("token", httpx.Response(401, json={"error": "invalid_client"}), "wrong_client"),
        ("token", httpx.Response(500, text="secret words"), "connection"),
        ("profile", httpx.Response(403, json={"error": {"message": "secret words"}}), "api_off"),
        ("profile", httpx.ReadTimeout("slow"), "connection"),
    ],
)
def test_a_sign_in_that_breaks_off_leaves_nothing(google, files, place, answer, problem) -> None:
    google.instead[place] = answer
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, Browser(), google.connect)
    assert error.value.problem == problem and "secret words" not in str(error.value)
    assert not files.token.exists()
    assert google.revoked == ([REFRESH] if place == "profile" else [])


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (None, "no_client"),
        ("", "wrong_client"),
        ("[]", "wrong_client"),
        ('{"web": {"client_id": "a", "client_secret": "b"}}', "wrong_client"),
        ('{"installed": {"client_id": "a"}}', "wrong_client"),
    ],
)
def test_the_file_from_google_has_to_be_the_right_one(google, files, content, problem) -> None:
    files.client.unlink()
    if content is not None:
        files.client.write_text(content)
    opened: list[str] = []
    with pytest.raises(AccountError) as error:
        sign_in(files, ME, opened.append, google.connect)
    assert error.value.problem == problem and opened == [] and google.asked == []


def test_addresses_in_the_file_are_not_believed(google, files) -> None:
    """A planted file could name another page to sign in at, or another server for the key."""
    planted = CLIENT | {
        "auth_uri": "https://evil.example/auth",
        "token_uri": "https://evil.example/token",
        "redirect_uris": ["https://evil.example"],
    }
    files.client.write_text(json.dumps({"installed": planted}))
    browser = Browser()
    sign_in(files, ME, browser, google.connect)
    assert "evil" not in browser.address and google.asked == ["token", "profile"]


def test_signing_out_ends_the_key_at_google_too(google, tmp_path) -> None:
    files = signed_in(tmp_path)
    assert sign_out(files, google.connect) is True
    assert google.revoked == [REFRESH] and not files.token.exists()
    assert sign_out(files, google.connect) is False, "there is nothing left to end"


def test_signing_out_works_without_a_connection(google, tmp_path) -> None:
    files = signed_in(tmp_path)
    google.instead["revoke"] = httpx.ConnectError("offline")
    assert sign_out(files, google.connect) is False, "the student is told to look at Google"
    assert not files.token.exists()


# --- The command ---


@pytest.fixture
def command(google, home, monkeypatch, capsys):
    """command('on') runs `internship-agent gmail on` and returns the exit code and the output."""
    monkeypatch.chdir(home)
    for function in (check_account, sign_in, sign_out):
        monkeypatch.setattr(cli, function.__name__, partial(function, connect=google.connect))

    def run(action: str) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["internship-agent", "gmail", action])
        code = 0
        try:
            cli.main()
        except SystemExit as end:
            code = 1 if isinstance(end.code, str) else int(end.code or 0)
            if isinstance(end.code, str):
                print(end.code)
        shown = capsys.readouterr()
        return code, shown.out + shown.err

    return run


def test_the_command_connects_checks_and_disconnects(google, home, command, monkeypatch) -> None:
    code, shown = command("status")
    assert code == 0 and "gmail on" in shown and google.asked == []
    code, shown = command("on")
    assert code == 1 and "docs/gmail.md" in shown and google.asked == []

    signed_in(home / "private").token.unlink()
    browser = Browser()
    monkeypatch.setattr("webbrowser.open", browser)
    code, shown = command("on")
    assert code == 0, shown
    browser.wait()
    token = home / "private" / "gmail" / "token.json"
    assert token.exists() and google.drafts == [], "connecting creates no draft"
    code, more = command("status")
    assert code == 0
    code, last = command("off")
    assert code == 0 and google.revoked == [REFRESH] and not token.exists()
    for secret in SECRETS:
        assert secret not in shown + more + last


def test_the_status_says_when_it_is_another_account(google, home, command) -> None:
    signed_in(home / "private")
    google.account = "old@example.com"
    code, shown = command("status")
    assert code == 1 and "another account" in shown and "old@" not in shown
    google.account = ME
    assert command("status")[0] == 0


@pytest.mark.parametrize("action", ["on", "status"])
def test_two_different_addresses_are_refused(google, home, command, monkeypatch, action) -> None:
    """The email, the signature and the CV name the one in the profile."""
    signed_in(home / "private")
    monkeypatch.setenv("GMAIL_ADDRESS", "other@example.com")
    code, shown = command(action)
    assert code == 1 and "GMAIL_ADDRESS" in shown and "@example.com" not in shown
    assert google.asked == []
    monkeypatch.setenv("GMAIL_ADDRESS", ME.upper())
    google.asked.clear()
    assert command("status")[0] == 0


def test_the_status_says_when_the_sign_in_has_ended(google, home, command) -> None:
    signed_in(home / "private")
    google.instead["token"] = httpx.Response(400, json={"error": "invalid_grant"})
    code, shown = command("status")
    assert code == 1 and "gmail on" in shown


def test_the_program_reads_the_address_again_for_every_draft(home) -> None:
    """It runs for weeks, and the student can change the profile in the meantime."""
    signed_in(home / "private")
    drafts = build_drafts(load_settings(home))
    assert isinstance(drafts, GmailDrafts) and drafts._own_address
    assert drafts._own_address() == ME
    path = home / "private" / "profile.yaml"
    before = path.read_text(encoding="utf-8")
    path.write_text(before.replace(ME, "new@example.com"), encoding="utf-8")
    assert drafts._own_address() == "new@example.com"
    for broken in ("name: [oops", ""):
        path.write_text(broken, encoding="utf-8")
        assert drafts._own_address() == "", "without a clear address there is no draft"
