"""A small Telegram Bot API client."""

import contextlib
import logging
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

LONGEST_MESSAGE = 4096

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Button:
    text: str
    action: str = ""
    url: str = ""


Keyboard = list[list[Button]]


@dataclass(frozen=True)
class Event:
    """A button press or a text message from the owner."""

    message_id: int
    action: str = ""
    text: str = ""
    reply_to: int | None = None


class Chat(Protocol):
    def send(self, html: str, keyboard: Keyboard | None = None) -> int: ...

    def send_file(self, name: str, content: bytes, caption: str) -> int: ...

    def remove_buttons(self, message_id: int) -> None: ...


class TelegramError(Exception):
    """Telegram refused a call. The message never contains the bot token."""


def _keyboard_json(keyboard: Keyboard) -> dict[str, Any]:
    def as_json(button: Button) -> dict[str, str]:
        if button.url:
            return {"text": button.text, "url": button.url}
        return {"text": button.text, "callback_data": button.action}

    return {"inline_keyboard": [[as_json(button) for button in row] for row in keyboard]}


class TelegramChat:
    def __init__(self, client: httpx.Client, token: str, chat_id: str = "") -> None:
        self._client = client
        self._base = f"https://api.telegram.org/bot{token}"
        self._chat_id = chat_id
        self._offset = 0

    def call(self, method: str, payload: dict[str, Any], patience: float = 20) -> Any:
        return self._post(method, patience, json=payload)

    def _post(self, method: str, patience: float, **body: Any) -> Any:
        # The token is part of the address, and httpx errors quote the address. Never chain them.
        try:
            response = self._client.post(f"{self._base}/{method}", timeout=patience, **body)
            data = response.json()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
            raise TelegramError(f"{method}: {type(error).__name__}") from None
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('description', 'unknown error')}")
        return data["result"]

    def send(self, html: str, keyboard: Keyboard | None = None) -> int:
        payload: dict[str, Any] = {
            "chat_id": self._chat_id,
            "text": html,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        if keyboard:
            payload["reply_markup"] = _keyboard_json(keyboard)
        return int(self.call("sendMessage", payload)["message_id"])

    def send_file(self, name: str, content: bytes, caption: str) -> int:
        fields = {"chat_id": self._chat_id, "caption": caption}
        sent = self._post("sendDocument", 60, data=fields, files={"document": (name, content)})
        return int(sent["message_id"])

    def remove_buttons(self, message_id: int) -> None:
        # Cosmetic: a leftover button is harmless, because every action checks the stored state.
        with contextlib.suppress(TelegramError):
            self.call(
                "editMessageReplyMarkup", {"chat_id": self._chat_id, "message_id": message_id}
            )

    def updates(self, seconds: int) -> list[dict[str, Any]]:
        """Long polling: returns as soon as something arrives, or empty after the given time."""
        payload = {
            "offset": self._offset,
            "timeout": seconds,
            "allowed_updates": ["message", "callback_query"],
        }
        found: list[dict[str, Any]] = self.call("getUpdates", payload, patience=seconds + 10)
        if found:
            self._offset = found[-1]["update_id"] + 1
        return found

    def events(self, seconds: int) -> list[Event]:
        updates = self.updates(seconds)
        events = [event for update in updates if (event := self._to_event(update))]
        if ignored := len(updates) - len(events):
            # Without who or what: it is somebody else's message.
            log.warning("Ignored from another Telegram account or chat: %s", ignored)
        return events

    def _to_event(self, update: dict[str, Any]) -> Event | None:
        """This bot has one owner. Everything else is dropped, without an answer.

        The chat alone does not say who wrote: in a group, every member could press a button. In a
        private chat, the chat has the number of the person, so both have to be the owner's.
        """
        press = update.get("callback_query")
        message = press.get("message") if press else update.get("message")
        if not message or not self._chat_id:
            return None
        sender = (press or message).get("from") or {}
        if {str(message["chat"]["id"]), str(sender.get("id"))} != {self._chat_id}:
            return None
        if press:
            # Stops the spinner on the button. Telegram refuses this for old presses.
            with contextlib.suppress(TelegramError):
                self.call("answerCallbackQuery", {"callback_query_id": press["id"]})
            return Event(message_id=message["message_id"], action=press.get("data", ""))
        reply = message.get("reply_to_message") or {}
        return Event(
            message_id=message["message_id"],
            text=message.get("text", ""),
            reply_to=reply.get("message_id"),
        )
