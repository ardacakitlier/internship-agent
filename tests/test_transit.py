import zipfile
from pathlib import Path

import pytest

from internship_agent import transit
from internship_agent.transit import Connection, Network, earliest_arrivals, minutes_between

# Stops about 5 km apart, so walking between them is out of range.
A, B, C = (52.10, 21.0), (52.15, 21.0), (52.20, 21.0)
C_NEARBY = (52.2010, 21.0)  # about 110 m from C


def at(clock: str) -> int:
    return transit.parse_time(f"{clock}:00")


def network(*connections: Connection) -> Network:
    stops = [A, B, C, C_NEARBY]
    return Network(stops, sorted(connections), transit._nearby(stops, 300))


def test_changes_vehicles() -> None:
    net = network(
        Connection(at("08:05"), at("08:15"), 0, 1, trip=1),
        Connection(at("08:18"), at("08:30"), 1, 2, trip=2),
    )
    assert earliest_arrivals(net, A, at("08:00"))[2] == at("08:30")


def test_misses_a_change_that_is_too_tight() -> None:
    net = network(
        Connection(at("08:05"), at("08:15"), 0, 1, trip=1),
        Connection(at("08:15"), at("08:27"), 1, 2, trip=2),
        Connection(at("08:25"), at("08:37"), 1, 2, trip=3),
    )
    assert earliest_arrivals(net, A, at("08:00"))[2] == at("08:37")


def test_staying_on_board_needs_no_change_time() -> None:
    net = network(
        Connection(at("08:05"), at("08:15"), 0, 1, trip=1),
        Connection(at("08:15"), at("08:27"), 1, 2, trip=1),
    )
    assert earliest_arrivals(net, A, at("08:00"))[2] == at("08:27")


def test_walks_to_a_neighbouring_stop() -> None:
    net = network(Connection(at("08:05"), at("08:20"), 0, 2, trip=1))
    arrival = earliest_arrivals(net, A, at("08:00"))[3]
    assert at("08:21") < arrival < at("08:23")


def test_unreachable_stop() -> None:
    minutes = transit.travel_minutes(network(), A)
    assert minutes[0] == 0
    assert minutes[2] is None


def test_minutes_between_prefers_walking_when_close() -> None:
    assert minutes_between(C, C_NEARBY, []) == 2
    assert minutes_between(A, C, []) is None
    assert minutes_between(A, C, [(*C_NEARBY, 20.0)]) == 22


@pytest.fixture
def feed(tmp_path: Path) -> Path:
    """Tuesday is a holiday with a Sunday service. Wednesday is the typical day."""
    path = tmp_path / "feed.zip"
    files = {
        "calendar_dates.txt": "date,service_id,exception_type\n"
        "20261222,sunday,1\n20261223,weekday,1\n20261223,metro,1\n20261226,weekday,1\n",
        "trips.txt": "trip_id,service_id\nbus,weekday\nbus2,weekday\nlate,weekday\n"
        "holiday,sunday\nM1,metro\n",
        "frequencies.txt": "trip_id,start_time,end_time,headway_secs\nM1,07:00:00,09:00:00,600\n",
        "stops.txt": "stop_id,stop_lat,stop_lon\na,52.10,21.0\nb,52.15,21.0\nc,52.20,21.0\n",
        "stop_times.txt": "trip_id,stop_sequence,stop_id,arrival_time,departure_time\n"
        "bus,1,b,08:15:00,08:15:00\nbus,0,a,08:05:00,08:05:00\n"
        "bus2,0,a,08:10:00,08:10:00\nbus2,1,b,08:20:00,08:20:00\n"
        "late,0,a,23:50:00,23:50:00\nlate,1,b,24:05:00,24:05:00\n"
        "holiday,0,a,08:00:00,08:00:00\nholiday,1,c,08:01:00,08:01:00\n"
        "M1,0,b,00:00:00,00:00:00\nM1,1,c,00:06:00,00:06:00\n",
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return path


def test_reads_a_typical_weekday(feed: Path) -> None:
    net = transit.read_network(feed)
    a, b, c = (net.stops.index(s) for s in (A, B, C))
    routes = {(x.from_stop, x.to_stop) for x in net.connections}
    assert routes == {(a, b), (b, c)}  # no holiday trip from a to c, and nothing at midnight
    assert net.connections == sorted(net.connections)


def test_metro_runs_at_its_interval(feed: Path) -> None:
    net = transit.read_network(feed)
    b = net.stops.index(B)
    metro = [x.departs for x in net.connections if x.from_stop == b]
    assert metro[:3] == [at("07:30"), at("07:40"), at("07:50")]
    # Bus at 08:05 reaches b at 08:15, then the 08:20 metro takes 6 minutes.
    assert earliest_arrivals(net, A, at("08:00"))[net.stops.index(C)] == at("08:26")
