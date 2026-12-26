"""A finished application becomes one draft in Gmail, and nothing can be sent."""

import base64
import json

import httpx
import pytest

from fake_google import ACCESS, CLIENT, REFRESH, FakeGoogle, as_raw, signed_in
from internship_agent.drafts import DraftError, GmailDraft, OutcomeUnknown
from internship_agent.gmail import GmailDrafts, page_of
from internship_agent.message import build_message
from internship_agent.web import OnlyDrafts, drafting_client

API = "https://gmail.googleapis.com/gmail/v1/users/me"


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def box(google, tmp_path) -> GmailDrafts:
    return GmailDrafts(signed_in(tmp_path), google.connect)


@pytest.fixture
def message(profile, cv):
    body = "Hello,\n\nzażółć gęślą jaźń, ğüşiöç.\n\n" + "a long line " * 40 + "\n\nAlex Example"
    return build_message(profile, "Staż: Büyük Veri", body, cv)


# --- What the client lets through ---


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("POST", f"{API}/messages/send"),
        ("POST", f"{API}/drafts/send"),
        ("POST", f"{API}/drafts/send?alt=json"),
        ("POST", f"{API}/drafts/"),
        ("POST", f"{API}/drafts?send=true"),
        ("POST", f"{API}/drafts/../messages/send"),
        ("POST", f"{API}/drafts%2Fsend"),
        ("POST", f"{API}/messages"),
        ("POST", f"{API}/messages/import"),
        ("PUT", f"{API}/drafts/r-1"),
        ("DELETE", f"{API}/drafts/r-1"),
        ("GET", f"{API}/drafts"),
        ("GET", f"{API}/drafts/r-1"),
        ("GET", f"{API}/drafts/r-1/x?format=raw"),
        ("GET", f"{API}/messages"),
        ("GET", f"{API}/messages/m1"),
        ("GET", f"{API}/threads"),
        ("GET", f"{API}/settings/filters"),
        ("POST", f"{API}/drafts\n"),
        ("POST", "https://gmail.googleapis.com/upload/gmail/v1/users/me/drafts"),
        ("POST", "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send"),
        ("POST", "https://gmail.googleapis.com/batch/gmail/v1"),
        ("POST", "https://gmail.googleapis.com/gmail/v1/users/other@example.com/drafts"),
        ("POST", "https://www.googleapis.com/gmail/v1/users/me/messages/send"),
        ("POST", "http://gmail.googleapis.com/gmail/v1/users/me/drafts"),
        ("POST", "https://gmail.googleapis.com:444/gmail/v1/users/me/drafts"),
        ("POST", "https://gmail.googleapis.com.evil.example/gmail/v1/users/me/drafts"),
        ("POST", "https://user@gmail.googleapis.com/gmail/v1/users/me/drafts"),
        ("GET", "https://oauth2.googleapis.com/token"),
        ("GET", "https://example.com/"),
    ],
)
def test_the_client_refuses_everything_but_drafts(method: str, url: str) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"left the computer: {request.method} {request.url}")

    with (
        drafting_client(httpx.MockTransport(server)) as client,
        pytest.raises((OnlyDrafts, httpx.InvalidURL)) as error,
    ):
        client.request(method, url)
    assert "messages" not in str(error.value), "the address can hold a key or a draft"


def test_a_disguised_method_is_refused(google) -> None:
    with google.connect() as client, pytest.raises(OnlyDrafts):
        client.post(f"{API}/drafts", headers={"X-HTTP-Method-Override": "PUT"}, json={})
    assert google.asked == []


def test_a_redirect_is_not_followed(google) -> None:
    google.instead["revoke"] = httpx.Response(307, headers={"Location": f"{API}/messages/send"})
    with google.connect() as client:
        answer = client.post("https://oauth2.googleapis.com/revoke", data={"token": "x"})
    assert answer.status_code == 307 and google.asked == ["revoke"]


# --- Creating a draft ---


def test_the_draft_holds_exactly_the_message(box, google, message, cv) -> None:
    assert box.create(message) == GmailDraft("r-1", "m1", is_confirmed=True)
    assert google.asked == ["token", "profile", "create", "read"]
    (draft,) = google.drafts
    assert draft["Subject"] == "Staż: Büyük Veri"
    assert [draft[name] for name in ("To", "Cc", "Bcc")] == [None] * 3
    text = draft.get_body(("plain",)).get_content()
    assert text.split() == message.get_body(("plain",)).get_content().split()
    ((name, content),) = [(a.get_filename(), a.get_content()) for a in draft.iter_attachments()]
    assert (name, content) == ("CV_Alex_Example.pdf", cv.read_bytes())
    assert google.forms == [{**CLIENT, "refresh_token": REFRESH, "grant_type": "refresh_token"}]


def changed(message, **headers):
    """What Gmail would give back if it had stored something else."""
    copy = build_copy(message)
    for name, value in headers.items():
        del copy[name]
        copy[name] = value
    return copy


def build_copy(message):
    import copy

    return copy.deepcopy(message)


def test_a_draft_that_is_not_the_preview_is_said(box, google, message) -> None:
    other_text, other_file, no_file = (build_copy(message) for _ in range(3))
    other_text.get_body(("plain",)).set_content("something else")
    (file,) = other_file.iter_attachments()
    file.set_content(b"other", maintype="application", subtype="pdf", filename=file.get_filename())
    no_file.set_payload([no_file.get_body(("plain",))])
    for stored in (
        changed(message, Subject="Another"),
        *(
            changed(message, **{name: "jobs@acme.example"})
            for name in ("To", "Cc", "Bcc", "Resent-To", "Resent-Cc", "Resent-Bcc")
        ),
        other_text,
        other_file,
        no_file,
    ):
        google.instead["read"] = httpx.Response(200, json={"message": {"raw": as_raw(stored)}})
        assert box.create(message).is_confirmed is False


def test_what_gmail_may_change_is_no_difference(box, google, message) -> None:
    # An empty field is no recipient either.
    empty = {"To": "", "Cc": ""}
    names = {"From": '"Alex" <alex@example.com>', "Message-ID": "<new@x>"}
    stored = changed(message, **names, **empty)
    google.instead["read"] = httpx.Response(200, json={"message": {"raw": as_raw(stored)}})
    assert box.create(message).is_confirmed is True


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ReadTimeout("slow"),
        httpx.Response(500),
        httpx.Response(200, content=b"no json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"message": {}}),
        httpx.Response(200, json={"message": {"raw": "%%%"}}),
        httpx.Response(200, json={"message": {"raw": 5}}),
    ],
)
def test_a_draft_that_cannot_be_read_again_still_exists(box, google, message, answer) -> None:
    google.instead["read"] = answer
    assert box.create(message) == GmailDraft("r-1", "m1", is_confirmed=False)
    assert len(google.drafts) == 1


# --- When it goes wrong ---


@pytest.mark.parametrize(
    ("place", "answer", "problem"),
    [
        ("token", httpx.ConnectError("offline"), "connection"),
        ("token", httpx.ReadTimeout("slow"), "connection"),
        ("token", httpx.Response(503), "connection"),
        ("token", httpx.Response(429, json={}), "connection"),
        ("token", httpx.Response(400, json={"error": "invalid_grant"}), "login"),
        ("token", httpx.Response(401, json={"error": "invalid_client"}), "login"),
        ("token", httpx.Response(200, json={"access_token": ACCESS, "scope": "other"}), "login"),
        ("token", httpx.Response(200, content=b"no json"), "login"),
        ("profile", httpx.ConnectError("offline"), "connection"),
        ("profile", httpx.Response(503), "connection"),
        ("profile", httpx.Response(401, json={}), "login"),
        ("profile", httpx.Response(403, json={"error": "secret words"}), "login"),
        ("profile", httpx.Response(200, json={"emailAddress": "old@example.com"}), "account"),
        ("profile", httpx.Response(200, json={"emailAddress": "al.ex@example.com"}), "account"),
        ("profile", httpx.Response(200, json={}), "account"),
        ("create", httpx.ConnectError("offline"), "connection"),
        ("create", httpx.ConnectTimeout("slow"), "connection"),
        ("create", httpx.Response(401, json={}), "login"),
        ("create", httpx.Response(403, json={"error": "secret words"}), "refused"),
        ("create", httpx.Response(413), "refused"),
        ("create", httpx.Response(429), "refused"),
    ],
)
def test_a_known_failure_is_safe_to_try_again(box, google, message, place, answer, problem) -> None:
    google.instead[place] = answer
    with pytest.raises(DraftError) as error:
        box.create(message)
    assert error.value.problem == problem
    assert "secret words" not in str(error.value) and ACCESS not in str(error.value)
    assert google.asked.count("create") <= 1 and google.drafts == []
    google.instead.clear()
    assert box.create(message).is_confirmed


def test_another_account_gets_no_request_for_a_draft(box, google, message) -> None:
    google.account = "old@example.com"
    with pytest.raises(DraftError) as error:
        box.create(message)
    assert error.value.problem == "account"
    assert google.asked == ["token", "profile"] and google.drafts == []
    google.account = "Alex@Example.com"  # Capitals make no other address.
    assert box.create(message).is_confirmed


def test_the_address_is_read_again_before_every_draft(google, tmp_path, message) -> None:
    """`start` can run for weeks, and still hold the profile from before a change."""
    now = ["alex@example.com"]
    box = GmailDrafts(signed_in(tmp_path), google.connect, own_address=lambda: now[0])
    assert box.create(message).is_confirmed
    for other in ("new@example.com", ""):
        now[0], google.asked = other, []
        with pytest.raises(DraftError) as error:
            box.create(message)
        assert error.value.problem == "account" and google.asked == []
    assert len(google.drafts) == 1


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ReadTimeout("slow"),
        httpx.ReadError("reset"),
        httpx.WriteError("reset"),
        httpx.RemoteProtocolError("hung up"),
        httpx.Response(500),
        httpx.Response(503, json={"id": "r-1", "message": {"id": "m1"}}),
        httpx.Response(302, headers={"Location": "https://example.com"}),
        httpx.Response(200, content=b"<html>"),
        httpx.Response(200, json={}),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"id": "r-1", "message": None}),
        httpx.Response(200, json={"id": "", "message": {"id": "m1"}}),
        httpx.Response(200, json={"id": "../x", "message": {"id": "m1"}}),
        httpx.Response(200, json={"id": "r-1", "message": {"id": 'm1"><a'}}),
    ],
)
def test_without_a_clear_answer_nobody_knows(box, google, message, answer) -> None:
    google.instead["create"] = answer
    with pytest.raises(OutcomeUnknown):
        box.create(message)
    assert google.asked.count("create") == 1, "a second request could be a second draft"


def test_without_a_sign_in_nothing_is_asked(google, tmp_path, message) -> None:
    files = signed_in(tmp_path)
    box = GmailDrafts(files, google.connect)
    for content in (None, "", "{}", "[]", '{"refresh_token'):
        files.token.unlink(missing_ok=True)
        if content is not None:
            files.token.write_text(content)
        with pytest.raises(DraftError) as error:
            box.create(message)
        assert error.value.problem == "login"
    assert google.asked == []


def test_the_link_to_a_draft_names_no_account() -> None:
    assert page_of("m1") == "https://mail.google.com/mail/#drafts?compose=m1"
    assert page_of(None) == "https://mail.google.com/mail/#drafts"


def test_the_request_is_what_google_documents(box, google, message) -> None:
    """https://developers.google.com/workspace/gmail/api/guides/drafts: message.raw in base64url."""
    seen = []

    def remember(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "r-1", "message": {"id": "m1"}})

    google.instead["create"] = remember
    google.instead["read"] = httpx.Response(500)
    box.create(message)
    body = json.loads(seen[0].content)
    assert list(body) == ["message"] and list(body["message"]) == ["raw"]
    raw = base64.urlsafe_b64decode(body["message"]["raw"])
    headers = [line.partition(b":")[0] for line in raw.split(b"\r\n\r\n")[0].split(b"\r\n")]
    assert set(headers) == {b"From", b"Subject", b"MIME-Version", b"Content-Type"}
