"""Runs the dashboard on this computer only: internship-agent dashboard

A container is the one exception. There, 127.0.0.1 is the container itself, so the server listens on
every address in it, and `compose.yaml` opens the port on this computer only.
"""

import socket
import sys
import webbrowser
from collections.abc import Callable
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from ..settings import Settings
from ..store import Store
from .api import BUILD_COMMANDS, STATIC, create_app
from .demo import demo_home

HOST = "127.0.0.1"
_EVERYWHERE = "0.0.0.0"
# Docker and Podman put one of these into every container.
_CONTAINER_MARKS = (Path("/.dockerenv"), Path("/run/.containerenv"))


class CannotListen(Exception):
    pass


class _Server(uvicorn.Server):
    """Tells when it really accepts connections, so that the browser does not come too early."""

    def __init__(self, config: uvicorn.Config, on_ready: Callable[[], None]) -> None:
        super().__init__(config)
        self._on_ready = on_ready

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started:
            self._on_ready()


def _listen(port: int, in_container: bool = False) -> socket.socket:
    if in_container and not any(mark.exists() for mark in _CONTAINER_MARKS):
        raise CannotListen("--container: bu bir konteyner değil / this is not a container")
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        # Otherwise another program could take over the same port on Windows.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind((_EVERYWHERE if in_container else HOST, port))
    except OSError as error:
        listener.close()
        raise CannotListen(
            f"Port {port} kullanımda / is in use. Try: internship-agent dashboard --port {port + 1}"
        ) from error
    return listener


def _serve(app: FastAPI, listener: socket.socket, title: str, opens_browser: bool) -> None:
    url = f"http://{HOST}:{listener.getsockname()[1]}"

    def ready() -> None:
        print(f"{title}: {url}\nCtrl+C: durdur / stop", flush=True)
        if opens_browser:
            webbrowser.open(url)

    config = uvicorn.Config(app, log_level="warning", server_header=False)
    _Server(config, ready).run(sockets=[listener])


def run_dashboard(
    load: Callable[[], Settings],
    is_demo: bool,
    port: int,
    browser: bool,
    in_container: bool = False,
) -> None:
    """`load` reads the student's own settings. In demo mode it is never called."""
    if not (STATIC / "index.html").is_file():
        print(f"Sayfalar henüz derlenmemiş / The pages are not built yet:\n{BUILD_COMMANDS}\n")
    with _listen(port, in_container) as listener:
        if is_demo:
            with demo_home() as settings:
                app = create_app(settings, is_demo=True)
                _serve(app, listener, "InternOS (demo)", browser)
            return
        settings = load()
        if settings.database.exists():
            # Brings an older database up to date, with a backup, as every other command does.
            Store(settings.database).close()
        _serve(create_app(settings), listener, "InternOS", browser)
