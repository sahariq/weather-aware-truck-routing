"""Placing checkpoints on a route, and deciding which miles each one speaks for."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from .clients.osrm import RoadRoute
from .geo import Point, interpolate, simplify


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: Point
    seconds: float  # driving time from the origin
    covers_miles: float
    path: list[Point]  # the stretch of road this checkpoint speaks for


def place_checkpoints(route: RoadRoute, interval_miles: int) -> list[Checkpoint]:
    """A checkpoint at the origin, at every interval, and at the destination.

    Each checkpoint speaks for the road nearest to it, so it reaches halfway to its neighbours.
    The two ends only have one neighbour. With a 50 mile interval on a 120 mile route the
    checkpoints are at 0, 50, 100 and 120 and cover 25, 50, 35 and 10 miles: 120 in total.

    Distances are rounded to 0.1 mile up front, so the parts add up to exactly the length shown.
    """
    total = round(route.total_miles, 1)
    miles = [0.0]
    while miles[-1] + interval_miles < total:
        miles.append(miles[-1] + interval_miles)
    miles.append(total)

    halfway = [round((a + b) / 2, 1) for a, b in zip(miles, miles[1:], strict=False)]
    edges = [0.0, *halfway, total]
    checkpoints = []
    for mile, start, end in zip(miles, edges, edges[1:], strict=False):
        point, seconds = _locate(route, mile)
        checkpoints.append(
            Checkpoint(
                mile=round(mile, 1),
                point=point,
                seconds=seconds,
                covers_miles=round(end - start, 1),
                path=simplify(_stretch(route, start, end)),
            )
        )
    return checkpoints


def _locate(route: RoadRoute, mile: float) -> tuple[Point, float]:
    """Position and driving time at a given mile."""
    if mile >= route.total_miles:
        return route.path[-1], route.total_seconds
    after = max(bisect_left(route.miles, mile), 1)
    before = after - 1
    gap = route.miles[after] - route.miles[before]
    fraction = (mile - route.miles[before]) / gap if gap else 0.0
    seconds = route.seconds[before] + fraction * (route.seconds[after] - route.seconds[before])
    return interpolate(route.path[before], route.path[after], fraction), seconds


def _stretch(route: RoadRoute, start: float, end: float) -> list[Point]:
    first, last = bisect_right(route.miles, start), bisect_left(route.miles, end)
    return [_locate(route, start)[0], *route.path[first:last], _locate(route, end)[0]]
