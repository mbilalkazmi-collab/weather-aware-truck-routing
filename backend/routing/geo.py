"""Polyline geometry helpers: distances, checkpoint sampling and ETA interpolation."""

import math
from bisect import bisect_right
from dataclasses import dataclass

METERS_PER_MILE = 1609.344
EARTH_RADIUS_M = 6_371_008.8

LonLat = tuple[float, float]


def haversine_m(a: LonLat, b: LonLat) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def decode_polyline(encoded: str, precision: int = 6) -> list[LonLat]:
    """Decode a Google-encoded polyline into (lon, lat) pairs."""
    coords, index, lat, lon = [], 0, 0, 0
    factor = 10**precision
    while index < len(encoded):
        for is_lon in (False, True):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if is_lon:
                lon += delta
            else:
                lat += delta
        coords.append((lon / factor, lat / factor))
    return coords


@dataclass
class Path:
    """A route polyline with cumulative distance (m) and travel time (s) at every vertex."""

    coords: list[LonLat]
    cum_m: list[float]
    cum_s: list[float]

    @property
    def length_m(self) -> float:
        return self.cum_m[-1]

    @property
    def duration_s(self) -> float:
        return self.cum_s[-1]

    def at_distance(self, d_m: float) -> tuple[LonLat, float]:
        """Point and elapsed seconds at distance d_m along the path (linear interpolation)."""
        return self._interpolate(self.cum_m, self.cum_s, d_m)

    def _interpolate(self, keys: list[float], other: list[float], value: float) -> tuple[LonLat, float]:
        value = min(max(value, 0.0), keys[-1])
        i = max(1, min(bisect_right(keys, value), len(keys) - 1))
        k0, k1 = keys[i - 1], keys[i]
        f = 0.0 if k1 == k0 else (value - k0) / (k1 - k0)
        (x0, y0), (x1, y1) = self.coords[i - 1], self.coords[i]
        point = (x0 + f * (x1 - x0), y0 + f * (y1 - y0))
        return point, other[i - 1] + f * (other[i] - other[i - 1])


def build_path(coords: list[LonLat], segment_seconds: list[float], max_speed_mph: float) -> Path:
    """Cumulative arrays from per-segment durations, capping speed at max_speed_mph.

    The routing engine uses a car profile; capping each segment's speed is a
    simple truck adjustment (see DECISIONS.md).
    """
    max_mps = max_speed_mph * METERS_PER_MILE / 3600
    cum_m, cum_s = [0.0], [0.0]
    for (a, b), secs in zip(zip(coords, coords[1:]), segment_seconds, strict=True):
        dist = haversine_m(a, b)
        cum_m.append(cum_m[-1] + dist)
        cum_s.append(cum_s[-1] + max(secs, dist / max_mps))
    return Path(coords, cum_m, cum_s)


@dataclass(frozen=True)
class Sample:
    point: LonLat
    distance_m: float
    elapsed_s: float
    segment_m: float  # route length this checkpoint represents


def sample_checkpoints(path: Path, interval_mi: float) -> list[Sample]:
    """Checkpoints at 0, interval, 2*interval, ... plus the destination.

    Each checkpoint represents the stretch from halfway back to the previous
    checkpoint to halfway forward to the next, so segment lengths sum to the
    route length.
    """
    step = interval_mi * METERS_PER_MILE
    total = path.length_m
    distances = [i * step for i in range(int(total // step) + 1)]
    if total - distances[-1] > 1.0:
        distances.append(total)

    samples = []
    for i, d in enumerate(distances):
        start = (distances[i - 1] + d) / 2 if i > 0 else 0.0
        end = (d + distances[i + 1]) / 2 if i + 1 < len(distances) else total
        point, elapsed = path.at_distance(d)
        samples.append(Sample(point, d, elapsed, end - start))
    return samples


def remove_loops(coords: list[LonLat], segment_seconds: list[float]) -> tuple[list[LonLat], list[float]]:
    """Cut out any stretch that returns to a vertex already visited.

    A via point snapped onto a side road makes the router drive in and back
    out the same way; the out-and-back spur is not a real alternative.
    """
    key = lambda c: (round(c[0], 5), round(c[1], 5))  # noqa: E731
    out_c, out_s = [coords[0]], []
    seen = {key(coords[0]): 0}
    for c, secs in zip(coords[1:], segment_seconds, strict=True):
        k = key(c)
        if k in seen:  # back at an earlier vertex: drop the loop
            idx = seen[k]
            for dropped in out_c[idx + 1 :]:
                seen.pop(key(dropped), None)
            del out_c[idx + 1 :], out_s[idx:]
            continue
        out_c.append(c)
        out_s.append(secs)
        seen[k] = len(out_c) - 1
    return out_c, out_s


def thin(coords: list[LonLat], min_step_m: float) -> list[LonLat]:
    """Drop vertices closer than min_step_m to the last kept one (keeps both ends)."""
    if len(coords) < 3:
        return list(coords)
    kept = [coords[0]]
    for c in coords[1:-1]:
        if haversine_m(kept[-1], c) >= min_step_m:
            kept.append(c)
    kept.append(coords[-1])
    return kept
