"""How this program reads the web."""

import httpx

from . import __version__

USER_AGENT = f"internship-agent/{__version__} (personal internship search)"


def http_client() -> httpx.Client:
    return httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT})


class OnlyReading(Exception):
    """Something in a search tried to send data. That is a mistake in the program."""


def _refuse_to_send(request: httpx.Request) -> None:
    if request.method != "GET":
        raise OnlyReading(f"a search may only read, not {request.method} to {request.url.host}")


def reading_client() -> httpx.Client:
    """For searches. It can open pages, but not fill in a form, apply or send anything."""
    client = http_client()
    client.event_hooks = {"request": [_refuse_to_send]}
    return client


def _only_tell(request: httpx.Request) -> None:
    if request.url.host != "api.telegram.org" or not request.url.path.endswith("/sendMessage"):
        # Without the path, because the token stands in it.
        raise OnlyTelling(f"the daily run may only write to its owner, not to {request.url.host}")


class OnlyTelling(Exception):
    """The daily run tried more than a message. That is a mistake in the program."""


def telling_client() -> httpx.Client:
    """For the daily run. It can write a message on Telegram: no file, and it reads nothing."""
    client = http_client()
    client.follow_redirects = False
    client.event_hooks = {"request": [_only_tell]}
    return client
