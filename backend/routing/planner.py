"""Trip planning pipeline: routes -> checkpoints -> weather at ETA -> risk -> recommendation.

Also builds the corridor heatmap grid (0-48 h after departure) in the same
weather fetch so the frontend slider never needs another request.
"""

import math
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import clients, geo
from .recommend import explain, rank, summarize
from .risk import Risk, assess, continuous_index

ROUTE_COUNT = 3
TRUCK_MAX_SPEED_MPH = 65
HEATMAP_HOURS = 48
# Checkpoints and the heatmap share one 0.25° lattice (~28 km, the GFS grid) so
# Open-Meteo is asked about each location once; it meters every location as a call.
WEATHER_CELL_DEG = 0.25
HEATMAP_MAX_POINTS = 200
DETOUR_OFFSETS = (0.2, -0.2, 0.35, -0.35)  # fraction of straight-line distance
MAX_DETOUR_RATIO = 1.6  # reject detours longer than this vs the fastest route
DUPLICATE_OVERLAP = 0.85  # share of vertices within 1 km of an existing route
DETOUR_BUDGET_S = 15  # stop looking for extra routes after this, so a slow router cannot time out the request


class PlanError(Exception):
    """User-facing planning failure (bad input, no route...)."""


@dataclass
class TripRequest:
    origin: clients.Place
    destination: clients.Place
    departure: datetime  # aware, UTC
    load_lb: float
    interval_mi: int


# --- Routes ------------------------------------------------------------------

def _resample(path: geo.Path, step_m: float) -> list[tuple[float, float]]:
    """Points every step_m along the path (densifies long straight segments)."""
    n = max(2, int(path.length_m // step_m) + 1)
    return [path.at_distance(i * path.length_m / (n - 1))[0] for i in range(n)]


def _overlap(a: geo.Path, b: geo.Path) -> float:
    """Share of points along a lying within ~1 km of b."""
    b_cells = {(round(lon * 100), round(lat * 100)) for lon, lat in _resample(b, 500)}
    pts = _resample(a, 2000)

    def near(lon: float, lat: float) -> bool:
        cx, cy = round(lon * 100), round(lat * 100)
        return any((cx + dx, cy + dy) in b_cells for dx in (-1, 0, 1) for dy in (-1, 0, 1))

    return sum(near(*p) for p in pts) / len(pts)


def _detour_via(origin: clients.Place, dest: clients.Place, offset: float) -> tuple[float, float]:
    """A via point perpendicular to the origin->destination line at its midpoint."""
    mid_lon, mid_lat = (origin.lon + dest.lon) / 2, (origin.lat + dest.lat) / 2
    k = math.cos(math.radians(mid_lat))  # degrees of longitude are shorter away from the equator
    dx, dy = (dest.lon - origin.lon) * k, dest.lat - origin.lat
    return mid_lon + (-dy * offset) / k, mid_lat + dx * offset


def find_routes(origin: clients.Place, dest: clients.Place) -> list[geo.Path]:
    """Up to three distinct routes: OSRM alternatives, topped up with via-point detours."""
    started = time.monotonic()
    ends = [(origin.lon, origin.lat), (dest.lon, dest.lat)]
    to_path = lambda r: geo.build_path(geo.decode_polyline(r.polyline6), r.segment_seconds, TRUCK_MAX_SPEED_MPH)  # noqa: E731
    paths = [to_path(r) for r in clients.osrm_routes(ends, alternatives=ROUTE_COUNT)]
    if not paths:
        raise PlanError("No drivable route found between these places.")
    if paths[0].length_m < geo.METERS_PER_MILE:
        raise PlanError("Origin and destination are less than a mile apart.")

    for offset in DETOUR_OFFSETS:
        if len(paths) >= ROUTE_COUNT or time.monotonic() - started > DETOUR_BUDGET_S:
            break
        via = _detour_via(origin, dest, offset)
        try:
            detours = clients.osrm_routes([ends[0], via, ends[1]])
        except clients.RateLimited:
            break  # don't keep hammering a throttled router
        except clients.UpstreamError:
            continue  # optional extra route; keep what we already have
        for raw in detours:
            coords, secs = geo.remove_loops(geo.decode_polyline(raw.polyline6), raw.segment_seconds)
            if len(coords) < 2:
                continue
            cand = geo.build_path(coords, secs, TRUCK_MAX_SPEED_MPH)
            if cand.length_m > MAX_DETOUR_RATIO * paths[0].length_m:
                continue
            if all(_overlap(cand, p) < DUPLICATE_OVERLAP for p in paths):
                paths.append(cand)
    return paths[:ROUTE_COUNT]


# --- Heatmap grid ------------------------------------------------------------

def corridor_grid(paths: list[geo.Path]) -> tuple[list[tuple[float, float]], float]:
    """Grid points within one cell of any route (a 3x3 block around each route cell).

    Spacing is the smallest multiple of WEATHER_CELL_DEG that keeps the grid
    under HEATMAP_MAX_POINTS. Returns (points, spacing_deg).
    """
    pts = [p for path in paths for p in geo.thin(path.coords, 3000)]
    k = 1
    while True:
        spacing = k * WEATHER_CELL_DEG
        cells = {(round(lon / spacing), round(lat / spacing)) for lon, lat in pts}
        grid = {(cx + dx, cy + dy) for cx, cy in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        if len(grid) <= HEATMAP_MAX_POINTS:
            return sorted(_snap((cx * spacing, cy * spacing)) for cx, cy in grid), spacing
        k += 1


# --- Plan ----------------------------------------------------------------------

def _snap(point: tuple[float, float]) -> tuple[float, float]:
    """Nearest lattice node, rounded so equal nodes compare equal as dict keys."""
    return tuple(round(round(v / WEATHER_CELL_DEG) * WEATHER_CELL_DEG, 4) for v in point)


def plan_trip(req: TripRequest) -> dict:
    paths = find_routes(req.origin, req.destination)
    samples = [geo.sample_checkpoints(p, req.interval_mi) for p in paths]
    grid, spacing = corridor_grid(paths)

    start = req.departure.replace(minute=0, second=0, microsecond=0)
    longest_h = math.ceil(max(p.duration_s for p in paths) / 3600) + 1
    locations = sorted({_snap(s.point) for route in samples for s in route} | set(grid))
    weather = clients.forecast(locations, start, max(HEATMAP_HOURS, longest_h))
    by_cell = dict(zip(locations, weather, strict=True))

    routes, summaries = [], []
    for route_id, (path, route_samples) in enumerate(zip(paths, samples, strict=True)):
        checkpoints, segments = [], []
        for s in route_samples:
            eta = req.departure + timedelta(seconds=s.elapsed_s)
            wx = by_cell[_snap(s.point)]
            h = wx.hour_index(eta)
            result = assess(wx.wind_mph[h], wx.rain_in[h], wx.snow_in[h], req.load_lb)
            segment_mi = s.segment_m / geo.METERS_PER_MILE
            segments.append((result.risk, segment_mi))
            checkpoints.append(
                {
                    "lon": round(s.point[0], 5),
                    "lat": round(s.point[1], 5),
                    "mile": round(s.distance_m / geo.METERS_PER_MILE, 1),
                    "elapsed_s": round(s.elapsed_s),
                    "eta": eta.isoformat(),
                    "forecast_hour": (wx.start + timedelta(hours=h)).isoformat(),
                    "wind_mph": wx.wind_mph[h],
                    "gust_mph": wx.gust_mph[h],
                    "rain_in_hr": round(wx.rain_in[h], 3),
                    "snow_in_hr": round(wx.snow_in[h], 3),
                    "risk": result.risk.name,
                    "risk_score": int(result.risk),
                    "reasons": result.reasons,
                    "segment_mi": round(segment_mi, 2),
                }
            )
        summary = summarize(route_id, segments, path.duration_s)
        summaries.append(summary)
        routes.append(
            {
                "id": route_id,
                "distance_mi": round(path.length_m / geo.METERS_PER_MILE, 1),
                "duration_s": round(path.duration_s),
                "arrival": (req.departure + timedelta(seconds=path.duration_s)).isoformat(),
                "geometry": [[round(x, 5), round(y, 5)] for x, y in geo.thin(path.coords, 300)],
                "checkpoints": checkpoints,
                "miles_by_risk": {lvl.name: round(mi, 2) for lvl, mi in summary.miles_by_risk.items()},
                "avg_risk": round(summary.avg_risk, 3),
                "max_risk": max(seg[0] for seg in segments).name,
            }
        )

    ranked = rank(summaries)
    for position, s in enumerate(ranked, start=1):
        routes[s.route_id]["rank"] = position
    best = ranked[0]

    return {
        "origin": {"name": req.origin.name, "lat": req.origin.lat, "lon": req.origin.lon},
        "destination": {"name": req.destination.name, "lat": req.destination.lat, "lon": req.destination.lon},
        "departure": req.departure.isoformat(),
        "load_lb": req.load_lb,
        "interval_mi": req.interval_mi,
        "routes": routes,
        "recommended_route_id": best.route_id,
        "recommendation_reason": explain(best, ranked[1] if len(ranked) > 1 else None),
        "has_no_travel": best.miles_by_risk[Risk.NO_TRAVEL] > 0,
        "heatmap": {
            "start": start.isoformat(),
            "hours": HEATMAP_HOURS + 1,
            "spacing_deg": spacing,
            "points": [
                {
                    "lon": round(lon, 4),
                    "lat": round(lat, 4),
                    "index": [
                        round(continuous_index(w.wind_mph[h], w.rain_in[h], w.snow_in[h]), 2)
                        for h in range(HEATMAP_HOURS + 1)
                    ],
                }
                for (lon, lat), w in ((g, by_cell[g]) for g in grid)
            ],
        },
    }
