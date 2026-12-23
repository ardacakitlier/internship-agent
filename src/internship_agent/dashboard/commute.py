"""The commute page: Warsaw in travel times, and remote, hybrid and office work side by side.

The map is made of the minutes that the search keeps on disk, so no map service learns where the
student looks. Home and the university are never part of the answer. The squares and the bands are
wide enough that they only show the part of the city.
"""

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import median
from typing import get_args

from ..models import Workplace
from ..profile import Profile
from ..transit import WARSAW_BOX, Point, Reach, read_table, table_path
from . import schemas
from .queries import JobRow
from .views import Jobs

_WEST, _NORTH, _EAST, _SOUTH = WARSAW_BOX
_SQUARE = 500  # metres
_ROWS_PER_DEGREE = 111_320 / _SQUARE
_COLUMNS_PER_DEGREE = _ROWS_PER_DEGREE * math.cos(math.radians((_NORTH + _SOUTH) / 2))
_WIDTH = math.ceil((_EAST - _WEST) * _COLUMNS_PER_DEGREE)
_HEIGHT = math.ceil((_NORTH - _SOUTH) * _ROWS_PER_DEGREE)
_BANDS = (20, 30, 45, 60, None)
_SAME_SPOT = 1.5  # squares

# Rough, and only there to find one's way on the map.
_VISTULA: tuple[Point, ...] = (
    (52.090, 21.180), (52.118, 21.150), (52.140, 21.125), (52.165, 21.120), (52.188, 21.110),
    (52.207, 21.085), (52.222, 21.060), (52.236, 21.042), (52.249, 21.022), (52.262, 21.005),
    (52.277, 20.985), (52.290, 20.962), (52.310, 20.945), (52.335, 20.922), (52.370, 20.880),
)  # fmt: skip
_DISTRICTS: dict[str, Point] = {
    "Białołęka": (52.325, 20.995),
    "Bielany": (52.292, 20.930),
    "Mokotów": (52.193, 21.035),
    "Praga-Południe": (52.243, 21.100),
    "Rembertów": (52.260, 21.165),
    "Śródmieście": (52.226, 21.015),
    "Targówek": (52.278, 21.060),
    "Ursus": (52.194, 20.885),
    "Ursynów": (52.142, 21.035),
    "Wawer": (52.200, 21.180),
    "Wilanów": (52.155, 21.090),
    "Wola": (52.236, 20.957),
}


def commute_view(
    rows: Sequence[JobRow], profile: Profile, folder: Path, jobs: Jobs
) -> schemas.CommuteView:
    summaries = [jobs.summary(row) for row in rows]
    offices = {row.stored.id: _office(row) for row in rows}
    trips, spots = _trips(summaries, offices)
    return schemas.CommuteView(
        max_minutes=profile.max_commute_minutes,
        knows_campus=profile.campus is not None,
        map=_city(read_table(table_path(folder, "home"), profile.home.point)),
        groups=[_group(place, summaries) for place in get_args(Workplace)],
        trips=trips,
        spots=spots,
        without_address=sum(
            job.workplace != "remote" and not (job.commute and job.commute.is_exact)
            for job in summaries
        ),
        outdated=sum(
            bool(jobs.has_changed_since(row))
            for row, job in zip(rows, summaries, strict=True)
            if job.commute and job.commute.is_exact
        ),
    )


def _office(row: JobRow) -> Point | None:
    listing, decision = row.stored.job, row.stored.decision
    if decision and decision.office:
        return decision.office
    # Decisions of older versions do not have it.
    return None if listing.lat is None or listing.lon is None else (listing.lat, listing.lon)


def _trips(
    summaries: Sequence[schemas.JobSummary], offices: Mapping[int, Point | None]
) -> tuple[list[schemas.CommuteTrip], list[schemas.MapSpot]]:
    trips: list[schemas.CommuteTrip] = []
    spots: list[schemas.MapSpot] = []
    known = [(job.commute, job) for job in summaries if job.commute and job.commute.is_exact]
    for commute, job in sorted(known, key=lambda one: (one[0].minutes, one[1].title)):
        office = offices[job.id]
        trips.append(
            schemas.CommuteTrip(
                job_id=job.id,
                title=job.title,
                company=job.company,
                workplace=job.workplace,
                office_days=job.office_days,
                match=job.match,
                commute=commute,
                spot=_spot(office, spots) if office else None,
            )
        )
    return trips, spots


def _spot(office: Point, spots: list[schemas.MapSpot]) -> int | None:
    x, y = _place(office)
    if not _is_on_map(x, y):
        return None
    near = (one for one in spots if math.dist((x, y), (one.x, one.y)) < _SAME_SPOT)
    if (spot := next(near, None)) is None:
        spot = schemas.MapSpot(number=len(spots) + 1, x=x, y=y)
        spots.append(spot)
    return spot.number


def _group(workplace: Workplace, summaries: Sequence[schemas.JobSummary]) -> schemas.WorkplaceGroup:
    found = [job for job in summaries if job.workplace == workplace]
    exact = [job.commute for job in found if job.commute and job.commute.is_exact]
    weekly = [commute.weekly_hours for commute in exact if commute.weekly_hours is not None]
    points = [commute.points for commute in exact if commute.points is not None]
    return schemas.WorkplaceGroup(
        workplace=workplace,
        jobs=len(found),
        strong_matches=sum(job.match is not None and job.match.level == "strong" for job in found),
        minutes=round(median(commute.minutes for commute in exact)) if exact else None,
        weekly_hours=round(median(weekly), 1) if weekly else None,
        points=round(median(points)) if points else None,
    )


def _place(point: Point) -> tuple[float, float]:
    lat, lon = point
    return (
        round((lon - _WEST) * _COLUMNS_PER_DEGREE, 2),
        round((_NORTH - lat) * _ROWS_PER_DEGREE, 2),
    )


def _is_on_map(x: float, y: float) -> bool:
    return 0 <= x < _WIDTH and 0 <= y < _HEIGHT


def _city(reach: Sequence[Reach] | None) -> schemas.CityMap | None:
    if not reach:
        return None
    best: dict[tuple[int, int], float] = {}
    for lat, lon, minutes in reach:
        x, y = _place((lat, lon))
        if _is_on_map(x, y):
            square = (int(x), int(y))
            best[square] = min(minutes, best.get(square, math.inf))
    bands: dict[int | None, list[tuple[int, int]]] = {band: [] for band in _BANDS}
    for square, minutes in sorted(best.items()):
        bands[next(band for band in _BANDS if band is None or minutes <= band)].append(square)
    return schemas.CityMap(
        width=_WIDTH,
        height=_HEIGHT,
        bands=[schemas.MapBand(up_to=band, squares=squares) for band, squares in bands.items()],
        river=[_place(point) for point in _VISTULA],
        districts=[
            schemas.MapPlace(name=name, x=_place(point)[0], y=_place(point)[1])
            for name, point in _DISTRICTS.items()
        ],
    )
