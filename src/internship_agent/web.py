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
