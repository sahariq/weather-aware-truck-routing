"""Ranking routes in the brief's order, and explaining the result.

The brief ranks by: fewest Severe miles, fewest High miles, lowest average risk, shortest time.
It does not place No Travel. We compare No Travel miles before everything else, so a route with
none always beats a route with some. If every route has some, the advice is not to travel.
"""

from dataclasses import dataclass

from .risk import Risk


@dataclass(frozen=True)
class RouteScore:
    """What a route is judged on, rounded to what the user sees so the result can be checked."""

    route_id: str
    miles: dict[Risk, float]  # miles at each Risk level
    average_risk: float  # 0 (all Low) to 4 (all No Travel), weighted by miles
    minutes: int

    @property
    def ranking(self) -> tuple[float, float, float, float, int]:
        return (
            self.miles[Risk.NO_TRAVEL],
            self.miles[Risk.SEVERE],
            self.miles[Risk.HIGH],
            self.average_risk,
            self.minutes,
        )


def score_route(route_id: str, stretches: list[tuple[Risk, float]], seconds: float) -> RouteScore:
    """`stretches` is a list of (risk, miles), one per checkpoint."""
    miles = {risk: round(sum(m for r, m in stretches if r == risk), 1) for risk in Risk}
    total = sum(miles.values())
    average = sum(risk * m for risk, m in miles.items()) / total
    return RouteScore(route_id, miles, round(average, 2), round(seconds / 60))


# In the same order as RouteScore.ranking.
CRITERIA = [
    ("no_travel_miles", "No Travel miles", lambda v: f"{v:,.1f} mi"),
    ("severe_miles", "Severe miles", lambda v: f"{v:,.1f} mi"),
    ("high_miles", "High miles", lambda v: f"{v:,.1f} mi"),
    ("average_risk", "average risk", lambda v: f"{v:.2f}"),
    ("travel_time", "travel time", lambda v: duration_text(v)),
]


def recommend(scores: list[RouteScore]) -> tuple[list[RouteScore], dict]:
    """Return the scores best first, and the advice with its reasons."""
    ranked = sorted(scores, key=lambda score: score.ranking)
    best, *others = ranked
    do_not_travel = best.miles[Risk.NO_TRAVEL] > 0
    return ranked, {
        "route_id": best.route_id,
        "do_not_travel": do_not_travel,
        "reasons": [_why_better(best, other) for other in others],
        "tradeoff": None if do_not_travel else _tradeoff(ranked),
    }


def _why_better(best: RouteScore, other: RouteScore) -> dict:
    """The first measure, in ranking order, where the two routes differ."""
    for (key, label, show), ours, theirs in zip(CRITERIA, best.ranking, other.ranking, strict=True):
        if ours != theirs:
            return {
                "route_id": other.route_id,
                "decided_by": key,
                "text": f"Beats Route {other.route_id} on {label}: "
                f"{show(ours)} against {show(theirs)}.",
            }
    return {
        "route_id": other.route_id,
        "decided_by": None,
        "text": f"Equal to Route {other.route_id} on every measure.",
    }


def _tradeoff(ranked: list[RouteScore]) -> str | None:
    """Say what the safer route costs in time, since the brief's order always puts risk first."""
    best = ranked[0]
    fastest = min(ranked, key=lambda score: score.minutes)
    extra = best.minutes - fastest.minutes
    if extra <= 0:
        return None
    return f"It takes {duration_text(extra)} longer than the fastest, Route {fastest.route_id}."


def duration_text(minutes: int) -> str:
    hours, minutes = divmod(minutes, 60)
    if not hours:
        return f"{minutes} min"
    return f"{hours} h {minutes} min" if minutes else f"{hours} h"
