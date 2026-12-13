"""Routing with the public OSRM server (car profile, no key, at most one request a second)."""

import threading
import time
from collections import Counter
from dataclasses import dataclass

from django.conf import settings

from planner.errors import PlanError, UpstreamError
from planner.geo import METERS_PER_MILE, Point

from .http import get_json

SECONDS_BETWEEN_REQUESTS = 1.0
MAX_SNAP_MILES = 5


@dataclass(frozen=True)
class RoadRoute:
    """One drivable route. `miles[i]` and `seconds[i]` are the totals driven at `path[i]`."""

    path: list[Point]
    miles: list[float]
    seconds: list[float]
    roads: list[str]  # main road names, the longest first

    @property
    def total_miles(self) -> float:
        return self.miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.seconds[-1]


class OsrmClient:
    _lock = threading.Lock()
    _last_request = 0.0

    def routes(self, stops: list[Point]) -> list[RoadRoute]:
        """Routes through `stops`, fastest first. Alternatives are only offered for two stops."""
        coordinates = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in stops)
        params = {
            "overview": "full",
            "geometries": "geojson",
            "annotations": "duration,distance",
            "steps": "true",
        }
        if len(stops) == 2:
            params["alternatives"] = 3
        else:
            params["continue_straight"] = "true"  # no U-turn at a point we made up
        self._wait_for_turn()
        _, body = get_json(
            "routing", f"{settings.OSRM_URL}/route/v1/driving/{coordinates}", params, timeout=45
        )
        if body.get("code") in ("NoRoute", "NoSegment"):
            raise PlanError("no_route", "No road route was found between these two places.")
        if body.get("code") != "Ok":
            raise UpstreamError("upstream_failed", "The routing service could not plan this trip.")
        for index, waypoint in enumerate((body["waypoints"][0], body["waypoints"][-1])):
            if waypoint["distance"] / METERS_PER_MILE > MAX_SNAP_MILES:
                raise PlanError(
                    "no_road_nearby",
                    "There is no road near this place. Pick somewhere closer to a road.",
                    field=("origin", "destination")[index],
                )
        return [self._parse(route) for route in body["routes"]]

    @classmethod
    def _wait_for_turn(cls) -> None:
        with cls._lock:
            wait = cls._last_request + SECONDS_BETWEEN_REQUESTS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            cls._last_request = time.monotonic()

    @staticmethod
    def _parse(route: dict) -> RoadRoute:
        path = [tuple(point) for point in route["geometry"]["coordinates"]]
        miles, seconds = [0.0], [0.0]
        for leg in route["legs"]:
            annotation = leg["annotation"]
            for meters, duration in zip(
                annotation["distance"], annotation["duration"], strict=True
            ):
                miles.append(miles[-1] + meters / METERS_PER_MILE)
                seconds.append(seconds[-1] + duration)
        if len(path) != len(miles):
            raise UpstreamError("upstream_failed", "The routing service sent an unusable route.")
        # Per-road times leave out time lost at turns. Spread it so the total matches OSRM's.
        scale = route["duration"] * settings.TRUCK_TIME_FACTOR / seconds[-1] if seconds[-1] else 1
        return RoadRoute(path, miles, [s * scale for s in seconds], _main_roads(route))


def _main_roads(route: dict) -> list[str]:
    lengths = Counter()
    for leg in route["legs"]:
        for step in leg["steps"]:
            ref = step.get("ref", "").split(";")[0]
            # "I 80 Expr" and "I 80" are the same road to a driver.
            name = " ".join(ref.split()[:2]) or step.get("name", "")
            if name:
                lengths[name] += step["distance"]
    return [name for name, _ in lengths.most_common(2)]
