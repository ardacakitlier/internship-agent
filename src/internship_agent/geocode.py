"""Finds a company office on the map, through OpenStreetMap's Nominatim.

Only addresses from public listings are looked up here, never the student's home.
"""

import json
import re
import time

import httpx

from .store import Store
from .text import normalize
from .transit import Point

_URL = "https://nominatim.openstreetmap.org/search"
_WARSAW_BOX = "20.85,52.37,21.28,52.09"
# Nominatim finds "Prosta 51" but not "ul. Prosta 51".
_STREET_PREFIX = re.compile(r"\b(ul\.|ulica\b)\s*", re.IGNORECASE)
_SECONDS_BETWEEN_CALLS = 1.1  # Nominatim allows one request per second


class Geocoder:
    def __init__(self, client: httpx.Client, store: Store) -> None:
        self._client = client
        self._store = store
        self._last_call = 0.0

    def find(self, address: str) -> Point | None:
        key = f"geocode:{normalize(address)}"
        cached = self._store.get_meta(key)
        if cached is None:
            try:
                point = self._ask(address)
            except (httpx.HTTPError, ValueError, KeyError):
                return None  # Not cached, so the next listing tries again.
            cached = json.dumps(point)
            self._store.set_meta(key, cached)
        found = json.loads(cached)
        return (found[0], found[1]) if found else None

    def _ask(self, address: str) -> Point | None:
        time.sleep(max(0.0, self._last_call + _SECONDS_BETWEEN_CALLS - time.monotonic()))
        self._last_call = time.monotonic()
        street = _STREET_PREFIX.sub("", address)
        query = street if "wars" in normalize(street) else f"{street}, Warszawa"
        params: dict[str, str | int] = {
            "q": query,
            "format": "jsonv2",
            "limit": 1,
            "viewbox": _WARSAW_BOX,
            "bounded": 1,
        }
        response = self._client.get(_URL, params=params)
        response.raise_for_status()
        results = response.json()
        return (float(results[0]["lat"]), float(results[0]["lon"])) if results else None
