"""Door-to-door public transport times in Warsaw, computed locally from the city's timetable.

The home address never leaves the computer. Because every trip starts at home, one pass over the
timetable (the Connection Scan Algorithm) gives the arrival time at every stop in the city, and
each job is then a lookup.

Timetable: Miasto Stołeczne Warszawa / ZTM, https://api.um.warszawa.pl, packaged as GTFS by
Mikołaj Kuranowski, https://mkuran.pl/gtfs/
"""

import csv
import io
import json
import math
import statistics
import time
import zipfile
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

import httpx

FEED_URL = "https://mkuran.pl/gtfs/warsaw.zip"
CITY_CENTRE = (52.2297, 21.0122)
WARSAW_BOX = (20.85, 52.37, 21.28, 52.09)  # west, north, east, south

_FEED_MAX_AGE = 14 * 24 * 3600
_LEAVE_HOME = [h * 3600 + m * 60 for h, m in ((7, 30), (7, 40), (7, 50), (8, 0), (8, 10))]
_WINDOW = (7 * 3600 + 30 * 60, 10 * 3600 + 30 * 60)
_CHANGE_SECONDS = 60
_MAX_WALK = 1000  # metres, to or from a stop
_MAX_TRANSFER_WALK = 300
_METRES_PER_DEGREE = 111_320
_NEVER = 10**9

Point = tuple[float, float]
Reach = tuple[float, float, float]  # a stop, and the minutes to it


class Connection(NamedTuple):
    """One vehicle going from one stop to the next."""

    departs: int
    arrives: int
    from_stop: int
    to_stop: int
    trip: int


@dataclass(frozen=True)
class Network:
    stops: list[Point]
    connections: list[Connection]  # sorted by departure
    transfers: list[list[tuple[int, int]]]  # per stop: (other stop, seconds on foot)


def distance(a: Point, b: Point) -> float:
    """Straight-line metres. A flat approximation is accurate enough inside one city."""
    dy = (a[0] - b[0]) * _METRES_PER_DEGREE
    dx = (a[1] - b[1]) * _METRES_PER_DEGREE * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def walking_seconds(metres: float) -> int:
    """Streets are about 1.3 times longer than a straight line, walked at 1.3 m/s."""
    return round(metres)


def parse_time(value: str) -> int:
    hours, minutes, seconds = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def _rows(feed: zipfile.ZipFile, name: str, *columns: str) -> Iterator[list[str]]:
    with feed.open(name) as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
        header = next(reader)
        indexes = [header.index(column) for column in columns]
        for row in reader:
            if row:
                yield [row[i] for i in indexes]


def _typical_weekday(feed: zipfile.ZipFile) -> set[str]:
    """Services of the busiest weekday in the feed, which skips holidays."""
    services_on: dict[str, set[str]] = defaultdict(set)
    for day, service, kind in _rows(
        feed, "calendar_dates.txt", "date", "service_id", "exception_type"
    ):
        weekday = date(int(day[:4]), int(day[4:6]), int(day[6:])).weekday()
        if kind == "1" and weekday < 5:
            services_on[day].add(service)
    trips_in: dict[str, int] = defaultdict(int)
    for (service,) in _rows(feed, "trips.txt", "service_id"):
        trips_in[service] += 1
    return max(services_on.values(), key=lambda services: sum(trips_in[s] for s in services))


def _nearby(stops: list[Point], reach: int) -> list[list[tuple[int, int]]]:
    """For every stop, the others within reach. A grid keeps this from being quadratic."""
    size = reach / _METRES_PER_DEGREE
    # A degree of longitude is shorter than one of latitude, so cells are wider in degrees.
    width = size / math.cos(math.radians(stops[0][0])) if stops else size
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, (lat, lon) in enumerate(stops):
        grid[int(lat // size), int(lon // width)].append(index)
    result: list[list[tuple[int, int]]] = []
    for index, stop in enumerate(stops):
        row, column = int(stop[0] // size), int(stop[1] // width)
        close = []
        for r in range(row - 1, row + 2):
            for c in range(column - 1, column + 2):
                for other in grid.get((r, c), ()):
                    metres = distance(stop, stops[other])
                    if other != index and metres <= reach:
                        close.append((other, walking_seconds(metres)))
        result.append(close)
    return result


def read_network(feed_path: Path) -> Network:
    """Load the morning of a typical weekday."""
    start, end = _WINDOW
    with zipfile.ZipFile(feed_path) as feed:
        services = _typical_weekday(feed)
        trips = {
            trip
            for trip, service in _rows(feed, "trips.txt", "trip_id", "service_id")
            if service in services
        }
        repeated: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
        if "frequencies.txt" in feed.namelist():
            for trip, first, last, headway in _rows(
                feed, "frequencies.txt", "trip_id", "start_time", "end_time", "headway_secs"
            ):
                if trip in trips:
                    repeated[trip].append((parse_time(first), parse_time(last), int(headway)))

        # Per trip: (sequence, stop, arrival, departure)
        calls: dict[str, list[tuple[int, str, int, int]]] = defaultdict(list)
        for trip, sequence, stop, arrival, departure in _rows(
            feed,
            "stop_times.txt",
            "trip_id",
            "stop_sequence",
            "stop_id",
            "arrival_time",
            "departure_time",
        ):
            if trip not in trips:
                continue
            arrives, departs = parse_time(arrival), parse_time(departure)
            # Repeated trips hold offsets from their first stop, not real times.
            if trip in repeated or start <= departs <= end:
                calls[trip].append((int(sequence), stop, arrives, departs))

        stop_ids: dict[str, int] = {}
        stops: list[Point] = []
        used = {stop for trip_calls in calls.values() for _, stop, _, _ in trip_calls}
        for stop, lat, lon in _rows(feed, "stops.txt", "stop_id", "stop_lat", "stop_lon"):
            if stop in used:
                stop_ids[stop] = len(stops)
                stops.append((float(lat), float(lon)))

    connections: list[Connection] = []
    run = 0
    for trip, trip_calls in calls.items():
        trip_calls.sort()
        begins = trip_calls[0][3]
        if trip in repeated:
            offsets = [
                moment - begins
                for first, last, headway in repeated[trip]
                for moment in range(first, last, headway)
                if start - 3600 <= moment <= end
            ]
        else:
            offsets = [0]
        for offset in offsets:
            run += 1
            for (_, a, _, departs), (_, b, arrives, _) in pairwise(trip_calls):
                if start <= departs + offset <= end:
                    connections.append(
                        Connection(
                            departs + offset, arrives + offset, stop_ids[a], stop_ids[b], run
                        )
                    )
    connections.sort()
    return Network(stops, connections, _nearby(stops, _MAX_TRANSFER_WALK))


def earliest_arrivals(network: Network, origin: Point, leave: int) -> list[int]:
    """Connection Scan: when each stop can be reached, leaving the origin at the given second."""
    best = [_NEVER] * len(network.stops)
    for index, stop in enumerate(network.stops):
        metres = distance(origin, stop)
        if metres <= _MAX_WALK:
            best[index] = leave + walking_seconds(metres)
    on_board: set[int] = set()
    first = bisect_left(network.connections, (leave,))
    for departs, arrives, a, b, trip in network.connections[first:]:
        if trip not in on_board:
            if best[a] + _CHANGE_SECONDS > departs:
                continue
            on_board.add(trip)
        if arrives < best[b]:
            best[b] = arrives
            for other, walk in network.transfers[b]:
                if arrives + walk < best[other]:
                    best[other] = arrives + walk
    return best


def travel_minutes(network: Network, origin: Point) -> list[float | None]:
    """Median minutes from the origin to each stop, over several departure times."""
    runs = [
        [arrival - leave for arrival in earliest_arrivals(network, origin, leave)]
        for leave in _LEAVE_HOME
    ]
    medians = (statistics.median(times) for times in zip(*runs, strict=True))
    return [round(m / 60, 1) if m < _NEVER // 2 else None for m in medians]


def minutes_between(origin: Point, target: Point, reachable: Iterable[Reach]) -> int | None:
    """Best of walking all the way, or riding to a stop near the target and walking on."""
    direct = distance(origin, target)
    options = [walking_seconds(direct) / 60] if direct <= 2 * _MAX_WALK else []
    for lat, lon, minutes in reachable:
        metres = distance((lat, lon), target)
        if metres <= _MAX_WALK:
            options.append(minutes + walking_seconds(metres) / 60)
    return math.ceil(min(options)) if options else None


def table_path(folder: Path, name: str) -> Path:
    return folder / f"from_{name}.json"


def read_table(path: Path, origin: Point, feed_time: float | None = None) -> list[Reach] | None:
    """The minutes to every stop. None when they are for another place or timetable."""
    try:
        table = json.loads(path.read_text(encoding="utf-8"))
        if table["origin"] != list(origin) or feed_time not in {None, table["feed"]}:
            return None
        stops = [(float(lat), float(lon), float(minutes)) for lat, lon, minutes in table["stops"]]
        return stops if all(math.isfinite(number) for stop in stops for number in stop) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None  # missing, of an older version, or cut off in the middle


def write_table(path: Path, origin: Point, stops: Sequence[Reach], feed_time: float = 0) -> None:
    table = {"origin": origin, "feed": feed_time, "stops": stops}
    path.write_text(json.dumps(table), encoding="utf-8")


class WarsawTransit:
    """Travel times from home, and from the university when it is known.

    They are kept on disk until the timetable or the place changes. The timetable of the morning
    stands in for the whole day.
    """

    def __init__(self, folder: Path, home: Point, campus: Point | None = None) -> None:
        self._folder = folder
        self._feed = folder / "warsaw.zip"
        self._origins = {"home": home} | ({"campus": campus} if campus else {})
        self._reachable: dict[str, list[Reach]] = {}

    def prepare(self, client: httpx.Client) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        age = time.time() - self._feed.stat().st_mtime if self._feed.exists() else math.inf
        if age > _FEED_MAX_AGE:
            try:
                self._download(client)
            except httpx.HTTPError:
                if not self._feed.exists():
                    raise
                # A slightly old timetable still gives good estimates.
        feed_time = self._feed.stat().st_mtime
        network = None
        for name, origin in self._origins.items():
            path = table_path(self._folder, name)
            found = read_table(path, origin, feed_time)
            if found is None:
                network = network or read_network(self._feed)  # slow, so once for both
                minutes = travel_minutes(network, origin)
                found = [
                    (*stop, m)
                    for stop, m in zip(network.stops, minutes, strict=True)
                    if m is not None
                ]
                write_table(path, origin, found, feed_time)
            self._reachable[name] = found
        if "campus" not in self._origins:
            table_path(self._folder, "campus").unlink(missing_ok=True)

    def minutes_to(self, target: Point, from_campus: bool = False) -> int | None:
        name = "campus" if from_campus else "home"
        if name not in self._reachable:
            return None
        return minutes_between(self._origins[name], target, self._reachable[name])

    def _download(self, client: httpx.Client) -> None:
        partial = self._feed.with_suffix(".part")
        with client.stream("GET", FEED_URL, timeout=120) as response:
            response.raise_for_status()
            with partial.open("wb") as file:
                for chunk in response.iter_bytes():
                    file.write(chunk)
        partial.replace(self._feed)


class RoughCommute:
    """A guess from the distance alone, so a demo does not have to download the timetable."""

    def __init__(self, home: Point, campus: Point | None = None) -> None:
        self._home = home
        self._campus = campus or home

    def minutes_to(self, target: Point, from_campus: bool = False) -> int:
        origin = self._campus if from_campus else self._home
        return 10 + round(distance(origin, target) / 250)
