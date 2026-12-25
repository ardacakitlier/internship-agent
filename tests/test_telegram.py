import json

import httpx
import pytest

from internship_agent.telegram import Button, TelegramChat, TelegramError

TOKEN = "123:SECRET"


def chat_with(handler, chat_id: str = "42") -> TelegramChat:
    return TelegramChat(httpx.Client(transport=httpx.MockTransport(handler)), TOKEN, chat_id)


def ok(result) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "result": result})


def test_send_with_buttons() -> None:
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return ok({"message_id": 7})

    keyboard = [[Button("Apply", "apply:1"), Button("Open", url="https://example.com")]]
    assert chat_with(handler).send("<b>Hi</b>", keyboard) == 7
    assert sent["reply_markup"]["inline_keyboard"] == [
        [
            {"text": "Apply", "callback_data": "apply:1"},
            {"text": "Open", "url": "https://example.com"},
        ]
    ]


def message(chat_id: int, **extra) -> dict:
    return {"message_id": 5, "from": {"id": chat_id}, "chat": {"id": chat_id}, **extra}


UPDATES = [
    {"update_id": 1, "message": message(666, text="/ara")},
    {
        "update_id": 2,
        "callback_query": {
            "id": "q",
            "from": {"id": 666},
            "data": "send:1",
            "message": message(666),
        },
    },
    {"update_id": 3, "message": message(42, text="hi", reply_to_message={"message_id": 4})},
    {
        "update_id": 4,
        "callback_query": {
            "id": "q",
            "from": {"id": 42},
            "data": "send:1",
            "message": message(42),
        },
    },
]


@pytest.mark.parametrize(("chat_id", "expected"), [("42", 2), ("", 0)])
def test_only_the_owner_is_heard(chat_id: str, expected: int) -> None:
    offsets = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("getUpdates"):
            offsets.append(json.loads(request.content)["offset"])
            return ok(UPDATES if len(offsets) == 1 else [])
        return httpx.Response(400, json={"ok": False, "description": "query is too old"})

    chat = chat_with(handler, chat_id)
    events = chat.events(0)
    assert len(events) == expected
    if events:
        assert (events[0].text, events[0].reply_to, events[1].action) == ("hi", 4, "send:1")
    chat.events(0)
    assert offsets == [0, 5]


@pytest.mark.parametrize("failure", ["network", "refused", "not json"])
def test_errors_never_contain_the_token(failure: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if failure == "network":
            raise httpx.ConnectTimeout(f"timeout for {request.url}", request=request)
        if failure == "refused":
            return httpx.Response(401, json={"ok": False, "description": "Unauthorized"})
        return httpx.Response(502, text="<html>")

    with pytest.raises(TelegramError) as caught:
        chat_with(handler).send("hi")
    assert "SECRET" not in str(caught.value)
    assert caught.value.__cause__ is None
