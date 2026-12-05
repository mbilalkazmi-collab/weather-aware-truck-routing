"""Thin clients for the keyless third-party APIs: Nominatim, OSRM and Open-Meteo.

Every call is cached (Django cache) and the two OSM-community services are
throttled to their published limit of one request per second per process.
"""

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.core.cache import cache

TIMEOUT_S = 20


class UpstreamError(Exception):
    """A third-party API failed or returned something unusable."""


class RateLimited(UpstreamError):
    """The API answered 429 (quota or per-minute limit)."""


class _Throttle:
    def __init__(self, min_interval_s: float):
        self.min_interval_s = min_interval_s
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            delay = self._last + self.min_interval_s - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


_nominatim_throttle = _Throttle(1.0)
_osrm_throttle = _Throttle(1.0)


def _get_json(url: str, params: dict, ttl_s: int, throttle: _Throttle | None = None):
    key = "http:" + hashlib.sha256(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached
    if throttle:
        throttle.wait()
    try:
        resp = requests.get(url, params=params, timeout=TIMEOUT_S, headers={"User-Agent": settings.HTTP_USER_AGENT})
    except requests.RequestException as exc:
        raise UpstreamError(f"{url}: {exc}") from exc
    if resp.status_code == 429:
        raise RateLimited(f"{url}: HTTP 429")
    if resp.status_code >= 500:
        raise UpstreamError(f"{url}: HTTP {resp.status_code}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise UpstreamError(f"{url}: HTTP {resp.status_code}, non-JSON body") from exc
    if resp.ok:
        cache.set(key, data, ttl_s)
    return data


# --- Geocoding ---------------------------------------------------------------

@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float


def geocode(query: str) -> Place | None:
    """Best match for a free-text US place, or None."""
    data = _get_json(
        f"{settings.NOMINATIM_URL}/search",
        {"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
        ttl_s=7 * 24 * 3600,
        throttle=_nominatim_throttle,
    )
    if not isinstance(data, list):
        raise UpstreamError(f"Nominatim: {data}")
    if not data:
        return None
    hit = data[0]
    return Place(hit["display_name"], float(hit["lat"]), float(hit["lon"]))


# --- Routing -----------------------------------------------------------------

@dataclass(frozen=True)
class RawRoute:
    polyline6: str
    segment_seconds: list[float]  # one entry per polyline segment


def osrm_routes(waypoints: list[tuple[float, float]], alternatives: int = 0) -> list[RawRoute]:
    """Driving routes through (lon, lat) waypoints. OSRM's demo server uses a car profile."""
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in waypoints)
    data = _get_json(
        f"{settings.OSRM_URL}/route/v1/driving/{coords}",
        {
            "alternatives": alternatives if alternatives else "false",
            "overview": "full",
            "geometries": "polyline6",
            "annotations": "duration",
            "steps": "false",
        },
        ttl_s=24 * 3600,
        throttle=_osrm_throttle,
    )
    if data.get("code") in ("NoRoute", "NoSegment"):
        return []
    if data.get("code") != "Ok":
        raise UpstreamError(f"OSRM: {data.get('code')} {data.get('message', '')}")
    return [
        RawRoute(r["geometry"], [s for leg in r["legs"] for s in leg["annotation"]["duration"]])
        for r in data["routes"]
    ]


# --- Weather -----------------------------------------------------------------

HOURLY_VARS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
BATCH_SIZE = 100  # locations per Open-Meteo request (keeps URLs short)


@dataclass(frozen=True)
class HourlyWeather:
    """Hourly series for one location, starting at `start` (UTC, on the hour)."""

    start: datetime
    wind_mph: list[float]
    gust_mph: list[float]
    rain_in: list[float]  # rain + convective showers, inches in the preceding hour
    snow_in: list[float]  # snowfall, inches in the preceding hour

    def hour_index(self, when: datetime) -> int:
        """Nearest hourly slot to `when`, clamped to the series."""
        i = round((when - self.start).total_seconds() / 3600)
        return min(max(i, 0), len(self.wind_mph) - 1)


def forecast(points: list[tuple[float, float]], start: datetime, hours: int) -> list[HourlyWeather]:
    """Hourly forecast for (lon, lat) points over [start, start + hours] (UTC)."""
    end = start + timedelta(hours=hours)
    out: list[HourlyWeather] = []
    for i in range(0, len(points), BATCH_SIZE):
        batch = points[i : i + BATCH_SIZE]
        data = _get_json(
            settings.OPEN_METEO_URL,
            {
                "latitude": ",".join(f"{lat:.2f}" for _, lat in batch),
                "longitude": ",".join(f"{lon:.2f}" for lon, _ in batch),
                "hourly": ",".join(HOURLY_VARS),
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",  # also converts snowfall from cm to inches
                "timezone": "GMT",
                "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
                "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
            },
            ttl_s=30 * 60,
        )
        if isinstance(data, dict) and data.get("error"):
            raise UpstreamError(f"Open-Meteo: {data.get('reason')}")
        items = data if isinstance(data, list) else [data]
        if len(items) != len(batch):
            raise UpstreamError("Open-Meteo returned the wrong number of locations")
        for item in items:
            h = item["hourly"]
            if any(len(h[var]) < hours + 1 for var in HOURLY_VARS):
                raise UpstreamError("Open-Meteo returned a truncated forecast")
            zero = lambda xs: [x or 0.0 for x in xs]  # noqa: E731  (nulls at the forecast edge)
            out.append(
                HourlyWeather(
                    start=start,
                    wind_mph=zero(h["wind_speed_10m"]),
                    gust_mph=zero(h["wind_gusts_10m"]),
                    rain_in=[a + b for a, b in zip(zero(h["rain"]), zero(h["showers"]), strict=True)],
                    snow_in=zero(h["snowfall"]),
                )
            )
    return out
