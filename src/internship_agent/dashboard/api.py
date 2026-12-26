"""The web application: a REST API under /api/v1, and the built pages.

Every address only reads, except the one that starts a search for listings."""

import logging
import mimetypes
import sqlite3
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from math import ceil
from pathlib import Path
from typing import Annotated, Any

import yaml
from fastapi import APIRouter, Depends, FastAPI, Query, Request, Response
from fastapi import Path as InPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.types import Scope

from .. import __version__
from ..agenda import with_timetable
from ..budget import AiBudget
from ..cv import CvDetails, load_details
from ..ics import write_calendar
from ..models import Workplace
from ..profile import Profile, load_profile
from ..settings import Settings
from ..store import JobStatus, StoreError
from . import schemas, views
from .analytics import analytics_view
from .calendar import Calendar
from .commute import commute_view
from .cv import cv_files, cv_view
from .positions import Position
from .queries import ApplicationSort, JobRow, JobSort, Order, Page, ReadOnlyStore
from .search import Searches, SearchRunning, next_search_at, search_view
from .security import error, protect
from .skills import skills_view

log = logging.getLogger(__name__)

STATIC = Path(__file__).with_name("static")
# Far enough for every calendar, and no arithmetic with dates can fail in between.
_FIRST_DAY, _LAST_DAY = date(2020, 1, 1), date(2099, 12, 31)
BUILD_COMMANDS = "npm --prefix frontend ci\nnpm --prefix frontend run build"
# Some Windows programs register .js as plain text, and browsers then refuse to run it.
for _type, _ending in (
    ("text/javascript", ".js"),
    ("text/css", ".css"),
    ("image/svg+xml", ".svg"),
    ("font/woff2", ".woff2"),
):
    mimetypes.add_type(_type, _ending)


class DashboardError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _utc_now() -> datetime:
    return datetime.now(UTC)


class _Data:
    """What one request may read. Opened for that request, and closed after it."""

    def __init__(self, settings: Settings, now: Callable[[], datetime]) -> None:
        self.settings = settings
        self.now = now
        exists = settings.database.exists()
        # Looking at the dashboard must not create a database.
        self.store = ReadOnlyStore(settings.database if exists else ":memory:")
        self.budget = AiBudget(self.store, settings, now)

    def written_profile(self) -> Profile:
        """The profile as it stands in the file."""
        path = self.settings.private / "profile.yaml"
        if not path.exists():
            raise DashboardError(404, "profile_missing", "Run `internship-agent setup` first.")
        try:
            return load_profile(path)
        except (ValueError, OSError, yaml.YAMLError) as problem:
            message = "private/profile.yaml has a mistake. `internship-agent check` shows it."
            raise DashboardError(503, "profile_invalid", message) from problem

    def profile(self) -> Profile:
        """With the classes of imported calendars, as the agent uses it to judge listings."""
        return with_timetable(self.written_profile(), self.store.calendar_events(), self.now())

    def cv_details(self) -> CvDetails:
        try:
            return load_details(self.settings.cv_details)
        except (ValueError, OSError, yaml.YAMLError) as problem:
            message = "private/cv.yaml has a mistake. `internship-agent check` shows where."
            raise DashboardError(503, "cv_details_invalid", message) from problem

    def job(self, job_id: int) -> JobRow:
        row = self.store.job_row(job_id)
        if row is None:
            raise DashboardError(404, "job_not_found", "There is no listing with this number.")
        return row

    def interviews(self, job_id: int | None = None) -> list[schemas.PlannedInterview]:
        try:
            profile = self.written_profile()
        except DashboardError:
            profile = None
        return Calendar(self.store, profile, self.now()).upcoming(job_id)

    def profile_or_none(self) -> Profile | None:
        """For pages that are useful without a profile too."""
        try:
            return self.profile()
        except DashboardError:
            return None


def _router(
    settings: Settings, is_demo: bool, now: Callable[[], datetime], searches: Searches
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1",
        responses={
            403: {"model": schemas.ErrorAnswer, "description": "Asked by another website"},
            422: {"model": schemas.ErrorAnswer, "description": "A parameter is not valid"},
            503: {"model": schemas.ErrorAnswer, "description": "Local data cannot be read"},
        },
    )

    def open_data() -> Iterator[_Data]:
        data = _Data(settings, now)
        try:
            yield data
        finally:
            data.store.close()

    Data = Annotated[_Data, Depends(open_data)]
    Search = Annotated[
        str, Query(max_length=100, description="Words in the title or company, any accents")
    ]
    PageNumber = Annotated[int, Query(ge=1, le=100_000)]
    PageSize = Annotated[int, Query(ge=1, le=100)]
    JobNumber = Annotated[int, InPath(ge=1, le=2**53)]
    not_found: dict[int | str, dict[str, Any]] = {404: {"model": schemas.ErrorAnswer}}

    @router.get("/health", tags=["system"])
    def health() -> schemas.Health:
        """Whether the server runs. Does not open the database."""
        return schemas.Health(
            is_demo=is_demo, version=__version__, has_database=settings.database.exists()
        )

    @router.get("/overview", tags=["overview"])
    def overview(data: Data) -> schemas.Overview:
        """Numbers and short lists for the first page."""
        return views.overview(
            data.store,
            data.profile_or_none(),
            settings,
            data.budget,
            data.now(),
            data.interviews(),
        )

    @router.get("/jobs", tags=["jobs"])
    def jobs(
        data: Data,
        q: Search = "",
        status: Annotated[list[JobStatus], Query()] = [],  # noqa: B006 - FastAPI copies it
        workplace: Workplace | None = None,
        location: Annotated[str | None, Query(max_length=200)] = None,
        min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
        position: Position | None = None,
        open_match: Annotated[
            bool,
            Query(
                description="Only recommended listings that are still listed, not answered and not "
                "being sent. With `min_score`, these are the strong matches of the overview"
            ),
        ] = False,
        sort: JobSort = "score",
        order: Order = "desc",
        page: PageNumber = 1,
        page_size: PageSize = 25,
    ) -> schemas.JobPage:
        """Listings the agent has found. Unknown values come last in both orders."""
        rows, total = data.store.find_jobs(
            Page(page, page_size),
            q,
            status,
            workplace,
            location,
            min_score,
            position,
            sort,
            order,
            only_open_matches=open_match,
        )
        describe = views.Jobs(data.profile_or_none())
        return schemas.JobPage(
            items=[describe.summary(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            pages=ceil(total / page_size),
        )

    @router.get("/jobs/filters", tags=["jobs"])
    def job_filters(data: Data) -> schemas.JobFilterOptions:
        """Values that exist in the data, so that no filter leads to an empty page by surprise."""
        counts = data.store.count_by_status()
        statuses: tuple[JobStatus, ...] = ("new", "offered", "applied", "skipped", "rejected")
        return schemas.JobFilterOptions(
            locations=[
                schemas.Counted(value=name, count=count) for name, count in data.store.locations()
            ],
            positions=[
                schemas.CountedPosition(value=name, count=count)
                for name, count in data.store.positions()
            ],
            statuses={status: counts.get(status, 0) for status in statuses},
        )

    @router.get("/jobs/{job_id}", tags=["jobs"], responses=not_found)
    def job(data: Data, job_id: JobNumber) -> schemas.JobDetail:
        """Everything known about one listing. The letter stays in Telegram."""
        row, profile = data.job(job_id), data.profile_or_none()
        cv = cv_files(data.store, profile, settings).chosen_for(job_id) if profile else None
        return views.Jobs(profile).detail(row, data.store, data.interviews(job_id), cv)

    @router.get("/search", tags=["search"])
    def search_state(data: Data) -> schemas.SearchView:
        """How far the search is that runs now, whether one can start, and the last ones."""
        return search_view(data.store, settings, data.profile_or_none(), is_demo, data.now())

    @router.post(
        "/search",
        tags=["search"],
        status_code=202,
        responses={
            **not_found,
            409: {"model": schemas.ErrorAnswer, "description": "Another search is running"},
            429: {"model": schemas.ErrorAnswer, "description": "The last one was minutes ago"},
        },
    )
    def start_search(data: Data) -> schemas.SearchStarted:
        """Read the public pages of all sources, and compare what is new with the profile.

        Always with the fixed rules, so it is free in every AI mode. It never applies, sends an
        email or a message, and it changes nothing that the student decided.
        """
        if is_demo:
            raise DashboardError(403, "demo_only", "The demo does not use the network.")
        profile = data.written_profile()
        if next_search_at(data.store, data.now()):
            raise DashboardError(429, "search_too_soon", "The last search was a few minutes ago.")
        data.store.close()  # The search writes, and must not wait for this request to end.
        try:
            searches.start(profile)
        except SearchRunning:
            raise DashboardError(409, "search_running", "Another search is running.") from None
        return schemas.SearchStarted(has_started=True)

    @router.get("/applications", tags=["applications"])
    def applications(
        data: Data,
        q: Search = "",
        state: Annotated[list[schemas.ApplicationState], Query()] = [],  # noqa: B006
        group: schemas.ApplicationGroup | None = None,
        sort: ApplicationSort = "changed",
        order: Order = "desc",
        page: PageNumber = 1,
        page_size: PageSize = 25,
    ) -> schemas.ApplicationPage:
        """Listings that were offered to the student, and how far each one got."""
        rows, total = data.store.find_applications(
            Page(page, page_size), q, state, sort, order, group
        )
        describe = views.Jobs(data.profile_or_none())
        return schemas.ApplicationPage(
            items=[describe.application(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            pages=ceil(total / page_size),
            states=data.store.count_by_state(),
        )

    @router.get("/calendar", tags=["calendar"], responses=not_found)
    def calendar(
        data: Data,
        week: Annotated[
            date | None,
            Query(ge=_FIRST_DAY, le=_LAST_DAY, description="A day of the week. Empty for this one"),
        ] = None,
    ) -> schemas.CalendarWeek:
        """Classes, imported events and interviews of one week, and the free time between them."""
        profile = data.written_profile()
        return Calendar(data.store, profile, data.now()).week(profile, week)

    @router.get(
        "/calendar/interviews.ics",
        tags=["calendar"],
        response_class=Response,
        responses={200: {"content": {"text/calendar": {}}, "description": "A calendar file"}},
    )
    def interviews_file(data: Data) -> Response:
        """The interviews to come, for any other calendar."""
        content = write_calendar(data.store.interviews(data.now()), data.now(), "InternOS")
        return Response(
            content,
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="interviews.ics"'},
        )

    @router.get("/commute", tags=["commute"], responses=not_found)
    def commute(data: Data) -> schemas.CommuteView:
        """The city in travel times, and the trips to the listings that are still open.

        Home and the university are never part of the answer.
        """
        profile = data.profile()
        rows = data.store.open_matches()
        return commute_view(rows, profile, settings.private / "transit", views.Jobs(profile))

    @router.get("/skills", tags=["skills"], responses=not_found)
    def skills(data: Data) -> schemas.SkillsView:
        """What open listings ask for, compared with the profile. Read from names, without AI."""
        return skills_view(data.store.possible_jobs(), data.profile())

    @router.get("/cv", tags=["cv"], responses=not_found)
    def cv(
        data: Data,
        listing: Annotated[
            int | None, Query(ge=1, le=2**53, description="For this one. Empty for all listings")
        ] = None,
    ) -> schemas.CvView:
        """The CV as it would be made now, what a program finds in the file, and its versions.

        Contact details, the files and the letters are never part of the answer.
        """
        row = data.job(listing) if listing is not None else None
        return cv_view(data.store, settings, data.written_profile(), data.cv_details(), row)

    @router.get("/analytics", tags=["analytics"])
    def analytics(data: Data) -> schemas.Analytics:
        """How applications went, by company, position and time, and what the AI cost for them."""
        return analytics_view(data.store, data.budget, settings, data.now())

    @router.get("/usage", tags=["usage"])
    def usage(data: Data, days: Annotated[int, Query(ge=7, le=90)] = 30) -> schemas.Usage:
        """The AI ledger. Days and months start at midnight in the timezone of the answer."""
        return views.usage(settings, data.budget, days)

    @router.get("/profile", tags=["profile"], responses=not_found)
    def profile(data: Data) -> schemas.ProfileView:
        """The student's profile, without contact details, home or the CV itself."""
        merged = data.profile()
        has_imported = merged.weekly_busy != data.written_profile().weekly_busy
        return views.profile_view(merged, settings, has_imported)

    @router.get("/settings", tags=["settings"])
    def read_settings(data: Data) -> schemas.SettingsView:
        """What is switched on. Never a key, password, token or address."""
        return views.settings_view(data.store, settings, __version__, is_demo)

    return router


class _Pages(StaticFiles):
    """The built frontend. Addresses such as /discover are pages inside it, not files."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as problem:
            is_page = "." not in Path(path).name
            if problem.status_code != 404 or not is_page:
                raise
            response = await super().get_response("index.html", scope)
        # Names in assets/ contain a hash of the content. Everything else may change.
        is_fixed = path.replace("\\", "/").startswith("assets/")
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if is_fixed else "no-cache"
        )
        return response


def create_app(
    settings: Settings,
    is_demo: bool = False,
    static: Path = STATIC,
    now: Callable[[], datetime] = _utc_now,
    searches: Searches | None = None,
) -> FastAPI:
    app = FastAPI(
        title="InternOS API",
        summary="What the internship agent found and did on this computer. It can start a search "
        "for listings, and nothing else.",
        version=__version__,
        openapi_url="/api/v1/openapi.json",
        # FastAPI's own pages load scripts from the internet. The build contains a local copy.
        docs_url=None,
        redoc_url=None,
    )
    protect(app)
    app.include_router(_router(settings, is_demo, now, searches or Searches(settings)))

    @app.exception_handler(DashboardError)
    def known_problem(_: Request, problem: DashboardError) -> Response:
        return error(problem.status, problem.code, problem.message)

    @app.exception_handler(StoreError)
    @app.exception_handler(sqlite3.Error)
    def unreadable_database(_: Request, problem: Exception) -> Response:
        log.warning("The database could not be read: %s", problem)
        return error(503, "database_unavailable", "The database cannot be read right now.")

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, problem: RequestValidationError) -> Response:
        fields = sorted({str(item["loc"][1]) for item in problem.errors()})  # ("query", name)
        return error(422, "invalid_request", f"Not a valid value: {', '.join(fields)}")

    @app.exception_handler(HTTPException)
    def http_problem(_: Request, problem: HTTPException) -> Response:
        codes = {404: "not_found", 405: "method_not_allowed"}
        code = codes.get(problem.status_code, "http_error")
        return error(problem.status_code, code, str(problem.detail))

    @app.exception_handler(Exception)
    def unexpected(_: Request, problem: Exception) -> Response:
        return error(500, "internal_error", "Something went wrong. The terminal shows more.")

    @app.get("/api/{path:path}", include_in_schema=False)
    def unknown_api(path: str) -> Response:
        return error(404, "not_found", "There is no such address in the API.")

    if (static / "index.html").is_file():
        app.mount("/", _Pages(directory=static, html=True))
    else:

        @app.get("/{path:path}", include_in_schema=False)
        def not_built(path: str) -> HTMLResponse:
            return HTMLResponse(
                "<!doctype html><title>InternOS</title><h1>The pages are not built yet</h1>"
                f"<p>Run this in the project folder, then restart:</p><pre>{BUILD_COMMANDS}</pre>",
                503,
            )

    return app
