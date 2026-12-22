import httpx
import pytest

from internship_agent import geocode
from internship_agent.geocode import Geocoder


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(geocode, "_SECONDS_BETWEEN_CALLS", 0)


@pytest.mark.parametrize(
    ("address", "query"),
    [
        ("ul. Prosta 51", "Prosta 51, Warszawa"),
        ("Ulica Prosta 51, 00-838 Warszawa", "Prosta 51, 00-838 Warszawa"),
        ("al. Jerozolimskie 100", "al. Jerozolimskie 100, Warszawa"),
        ("Plac Europejski 1, Warsaw", "Plac Europejski 1, Warsaw"),
    ],
)
def test_query_and_cache(store, address: str, query: str) -> None:
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["q"])
        return httpx.Response(200, json=[{"lat": "52.23", "lon": "20.98"}])

    geocoder = Geocoder(httpx.Client(transport=httpx.MockTransport(handler)), store)
    assert geocoder.find(address) == (52.23, 20.98)
    assert geocoder.find(address) == (52.23, 20.98)
    assert asked == [query], "the second lookup comes from the cache"


def test_unknown_address_is_remembered_but_an_outage_is_not(store) -> None:
    answers = iter([httpx.Response(503), httpx.Response(200, json=[])])
    client = httpx.Client(transport=httpx.MockTransport(lambda _: next(answers)))
    geocoder = Geocoder(client, store)
    assert geocoder.find("Prosta 51") is None  # outage
    assert geocoder.find("Prosta 51") is None  # really unknown
    assert geocoder.find("Prosta 51") is None  # cached, a third request would fail the test
