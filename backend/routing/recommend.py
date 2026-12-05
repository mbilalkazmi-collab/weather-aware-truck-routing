"""Route summaries and the lexicographic recommendation (pure functions, no I/O)."""

import math
from dataclasses import dataclass

from .risk import Risk


def _ceil_tenth(miles: float) -> float:
    return math.ceil(miles * 10 - 1e-6) / 10


@dataclass(frozen=True)
class RouteSummary:
    route_id: int
    miles_by_risk: dict[Risk, float]
    avg_risk: float  # distance-weighted mean of the 0-4 risk scores
    duration_s: float

    @property
    def sort_key(self) -> tuple:
        # Miles round *up* to 0.1 mi (any exposure counts) and the average to
        # 0.01, so float noise cannot decide a tie the next criterion should break.
        m = self.miles_by_risk
        return (
            _ceil_tenth(m[Risk.NO_TRAVEL]),  # No Travel ranks worse than Severe (DECISIONS.md)
            _ceil_tenth(m[Risk.SEVERE]),
            _ceil_tenth(m[Risk.HIGH]),
            round(self.avg_risk, 2),
            self.duration_s,
        )


def summarize(route_id: int, segments: list[tuple[Risk, float]], duration_s: float) -> RouteSummary:
    """segments: (risk, miles) for each checkpoint."""
    miles = {level: 0.0 for level in Risk}
    for level, mi in segments:
        miles[level] += mi
    total = sum(miles.values())
    avg = sum(level * mi for level, mi in segments) / total if total else 0.0
    return RouteSummary(route_id, miles, avg, duration_s)


def rank(summaries: list[RouteSummary]) -> list[RouteSummary]:
    """Best first: fewest No Travel, Severe, High miles, then lowest average risk, then fastest."""
    return sorted(summaries, key=lambda s: s.sort_key)


CRITERIA = ("No Travel miles", "Severe miles", "High miles", "average risk", "travel time")


def explain(best: RouteSummary, runner_up: RouteSummary | None) -> str:
    """One sentence naming the first criterion that separated the winner from the runner-up."""
    if runner_up is None:
        return "Only one route was found."
    for name, a, b in zip(CRITERIA, best.sort_key, runner_up.sort_key, strict=True):
        if a != b:
            if name == "travel time":
                diff_min = (b - a) / 60
                faster = f"{diff_min:.0f} min" if diff_min >= 1 else "under a minute"
                return f"Risk is tied with the next option; this route is {faster} faster."
            if name == "average risk":
                return f"Same Severe/High mileage as the next option, but lower average risk ({a:.2f} vs {b:.2f})."
            return f"Fewest {name}: {a:.1f} mi vs {b:.1f} mi on the next option."
    return "All criteria tie with the next option; picked the first route returned by the router."
