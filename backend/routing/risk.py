"""Weather risk classification for a single checkpoint (pure functions, no I/O).

Band edges follow the assessment table. Where the table's ranges touch
(e.g. rain "0.10-0.25" and "0.25-0.50"), the shared edge belongs to the
higher band. The top edge of Severe is inclusive because No Travel is
written as a strict ">" for rain and snow ("> 1.00", "> 3.0") but as "≥ 55"
for wind. See docs/DECISIONS.md.
"""

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


def classify_wind(mph: float) -> Risk:
    if mph >= 55:
        return Risk.NO_TRAVEL
    if mph >= 45:
        return Risk.SEVERE
    if mph >= 35:
        return Risk.HIGH
    if mph >= 25:
        return Risk.MODERATE
    return Risk.LOW


def classify_rain(in_per_hr: float) -> Risk:
    if in_per_hr > 1.00:
        return Risk.NO_TRAVEL
    if in_per_hr >= 0.50:
        return Risk.SEVERE
    if in_per_hr >= 0.25:
        return Risk.HIGH
    if in_per_hr >= 0.10:
        return Risk.MODERATE
    return Risk.LOW


def classify_snow(in_per_hr: float) -> Risk:
    if in_per_hr > 3.0:
        return Risk.NO_TRAVEL
    if in_per_hr >= 2.0:
        return Risk.SEVERE
    if in_per_hr >= 1.0:
        return Risk.HIGH
    if in_per_hr >= 0.5:
        return Risk.MODERATE
    return Risk.LOW


def apply_load_rules(wind_mph: float, load_lb: float) -> Risk | None:
    """Minimum risk imposed by wind for a given load, or None if no load rule fires."""
    if wind_mph >= 55:
        return Risk.NO_TRAVEL
    if wind_mph >= 45 and load_lb > 30_000:
        return Risk.NO_TRAVEL
    if wind_mph >= 35 and load_lb > 40_000:
        return Risk.SEVERE
    return None


@dataclass(frozen=True)
class Assessment:
    risk: Risk
    reasons: list[str]  # human-readable drivers of the final level (empty when Low)


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Worst of wind / rain / snow, then escalated by the load rules."""
    parts = [
        (classify_wind(wind_mph), f"Wind {wind_mph:.0f} mph"),
        (classify_rain(rain_in_hr), f"Rain {rain_in_hr:.2f} in/hr"),
        (classify_snow(snow_in_hr), f"Snow {snow_in_hr:.2f} in/hr"),
    ]
    load_risk = apply_load_rules(wind_mph, load_lb)
    if load_risk is not None and wind_mph < 55:  # at >= 55 mph the wind alone is No Travel
        parts.append((load_risk, f"Wind {wind_mph:.0f} mph with {load_lb:,.0f} lb load"))

    worst = max(level for level, _ in parts)
    reasons = [text for level, text in parts if level == worst and worst > Risk.LOW]
    return Assessment(worst, reasons)


def continuous_index(wind_mph: float, rain_in_hr: float, snow_in_hr: float) -> float:
    """Smooth 0-4 severity for the heatmap: piecewise-linear between band edges.

    floor(index) equals the discrete weather risk level (load rules excluded), so
    the colour scale lines up with the checkpoint colours while still showing
    weather building up inside the Low band.
    """
    def scale(value: float, edges: tuple[float, float, float, float], severe_inclusive: bool) -> float:
        points = (0.0, *edges)
        for level in range(4):
            lo, hi = points[level], points[level + 1]
            if value < hi:
                return level + (value - lo) / (hi - lo)
        if severe_inclusive and value == edges[-1]:
            return 3.99  # rain 1.00 / snow 3.0 are still Severe (2 dp survives the API's rounding)
        return 4.0

    return max(
        scale(wind_mph, (25, 35, 45, 55), severe_inclusive=False),
        scale(rain_in_hr, (0.10, 0.25, 0.50, 1.00), severe_inclusive=True),
        scale(snow_in_hr, (0.5, 1.0, 2.0, 3.0), severe_inclusive=True),
    )
