"""Keeps the dashboard between this computer's browser and this program.

The server listens on 127.0.0.1 only. That alone does not stop other websites that are open in the
same browser, so requests are also checked for where they come from.
"""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

# A name that an attacker points at 127.0.0.1 (DNS rebinding) is not in this list.
ALLOWED_HOSTS = ("127.0.0.1", "localhost")
# The pages send it with everything that is more than reading.
OWN_HEADER = "x-internos"

_HEADERS = {
    "Content-Security-Policy": "; ".join(
        (
            "default-src 'none'",
            "script-src 'self'",
            # Dialogs and charts set the position of their parts with inline styles.
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data:",
            "font-src 'self'",
            "connect-src 'self'",
            "base-uri 'none'",
            "form-action 'none'",
            "frame-ancestors 'none'",
        )
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}

_Next = Callable[[Request], Awaitable[Response]]


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


def _is_from_another_site(request: Request) -> bool:
    """Browsers say who asks. 'same-site' is another program on this computer's localhost."""
    site = request.headers.get("sec-fetch-site", "none")
    # Following a link is fine: the other site does not get to see the answer.
    is_navigation = request.headers.get("sec-fetch-mode") == "navigate"
    return site not in {"same-origin", "none"} and not is_navigation


def _may_start_something(request: Request) -> bool:
    """Another website can make a browser send a form to this program, also as a navigation. For a
    header of its own, the browser first asks this program, which never says yes."""
    site = request.headers.get("sec-fetch-site", "same-origin")
    return site == "same-origin" and request.headers.get(OWN_HEADER) == "1"


def protect(app: FastAPI) -> None:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS))

    @app.middleware("http")
    async def check_and_add_headers(request: Request, call_next: _Next) -> Response:
        is_api = request.url.path.startswith("/api/")
        is_reading = request.method in {"GET", "HEAD"}
        if is_api and (
            _is_from_another_site(request) or not (is_reading or _may_start_something(request))
        ):
            response: Response = error(403, "other_site", "Only the dashboard itself may ask this.")
        else:
            response = await call_next(request)
        response.headers.update(_HEADERS)
        if is_api:
            response.headers["Cache-Control"] = "no-store"
        return response
