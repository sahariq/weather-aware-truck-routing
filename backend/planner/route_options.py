"""Finding three genuinely different routes.

OSRM is asked for alternatives first, but for many trips it only offers one or two. The rest are
found by routing through a point placed to one side of the fastest route, which pushes the route
onto other roads. A candidate is only kept if a driver would see it as a real, sensible option.
"""

import math

from django.core.cache import cache

from .clients import RoutingClient
from .clients.osrm import RoadRoute
from .errors import PlanError
from .geo import Point, resample

WANTED_ROUTES = 3
MIN_TRIP_MILES = 1.0
MAX_SHARED = 0.75  # reject a route that shares more than this with one we already have
MAX_TIME_RATIO = 1.5  # reject a route that takes over 1.5 times as long as the fastest
MAX_BACKTRACK_MILES = 1.0  # reject a route that drives in and back out to reach our point
CACHE_SECONDS = 24 * 3600

# Where to place the extra point: how far along the fastest route, then how far to the side as a
# share of the straight-line trip length (the sign picks the side). Gentle detours come first.
VIA_POINTS = [
    (0.50, 0.15),
    (0.50, -0.15),
    (0.50, 0.25),
    (0.50, -0.25),
    (0.33, 0.20),
    (0.33, -0.20),
    (0.67, 0.20),
    (0.67, -0.20),
]


def find_route_options(client: RoutingClient, origin: Point, destination: Point) -> list[RoadRoute]:
    """Up to three distinct routes between two (lon, lat) points, fastest first."""
    key = f"routes:{origin}:{destination}".replace(" ", "")
    options = cache.get(key)
    if options is not None:
        return options

    offered = sorted(client.routes([origin, destination]), key=lambda r: r.total_seconds)
    fastest, *others = offered
    if fastest.total_miles < MIN_TRIP_MILES:
        # Two places over a mile apart, such as both ends of a lake, can share one nearest road.
        raise PlanError(
            "same_place", "Both places are on the same stretch of road.", field="destination"
        )
    options = [fastest]
    for route in others:
        if len(options) < WANTED_ROUTES and is_real_option(route, options):
            options.append(route)

    service_failed = False
    for along, aside in VIA_POINTS:
        if len(options) == WANTED_ROUTES:
            break
        via = point_beside(fastest, along, aside)
        try:
            route = _route_through(client, origin, via, destination)
        except PlanError as error:
            # Often just a point in a lake or the sea. The next point may work.
            service_failed = service_failed or error.status >= 500
            continue
        if route and is_real_option(route, options):
            options.append(route)

    options.sort(key=lambda r: r.total_seconds)
    if not service_failed:
        cache.set(key, options, CACHE_SECONDS)
    return options


def is_real_option(route: RoadRoute, accepted: list[RoadRoute]) -> bool:
    """True if the route is not a silly detour and not a near copy of an accepted one."""
    if route.total_seconds > MAX_TIME_RATIO * accepted[0].total_seconds:
        return False
    return all(shared_fraction(route, other) <= MAX_SHARED for other in accepted)


def shared_fraction(route: RoadRoute, other: RoadRoute) -> float:
    """Share of `route` that runs along `other`: within about a mile, less on short trips."""
    near = min(1.0, other.total_miles * 0.02)
    covered = {_cell(point, near) for point in resample(other.path, near / 2)}
    points = resample(route.path, near)
    shared = 0
    for point in points:
        x, y = _cell(point, near)
        shared += any((x + i, y + j) in covered for i in (-1, 0, 1) for j in (-1, 0, 1))
    return shared / len(points)


def _route_through(
    client: RoutingClient, origin: Point, via: Point, destination: Point
) -> RoadRoute | None:
    """A route pushed through `via`, or None if it has to drive in and back out to get there.

    Our point is rarely on a main road, so the first answer often leaves the highway, touches the
    point and returns. Asking again for the place where it left gives the route without that spur.
    """
    route = client.routes([origin, via, destination])[0]
    turn_off = spur_start(route)
    if turn_off:
        route = client.routes([origin, turn_off, destination])[0]
    return None if spur_start(route) else route


def spur_start(route: RoadRoute) -> Point | None:
    """Where the route first leaves a stretch it later drives back along, or None."""
    step = 0.1
    points = resample(route.path, step)
    first_seen, repeats = {}, []
    for index, point in enumerate(points):
        first = first_seen.setdefault(_cell(point, step), index)
        # Ignore squares seen moments ago: that is just the road bending.
        if index - first > 5:
            repeats.append(first)
    if len(repeats) * step <= min(MAX_BACKTRACK_MILES, route.total_miles * 0.03):
        return None
    return points[min(repeats)]


def point_beside(route: RoadRoute, along: float, aside: float) -> Point:
    """A point level with `along` (0 to 1) of the route, moved sideways from its direction."""
    path = route.path
    points = resample(path, route.total_miles / 100)
    lon, lat = points[int(along * (len(points) - 1))]
    (lon1, lat1), (lon2, lat2) = path[0], path[-1]
    squash = math.cos(math.radians(lat))  # a degree of longitude is shorter than one of latitude
    east, north = (lon2 - lon1) * squash, lat2 - lat1
    return (lon - north * aside / squash, lat + east * aside)


def _cell(point: Point, size_miles: float) -> tuple[int, int]:
    """Grid square containing the point, so nearby points can be matched with a set lookup."""
    lon, lat = point
    degrees = size_miles / 69
    # Rounding the latitude keeps the squares aligned for points that are close together.
    squash = math.cos(math.radians(round(lat)))
    return (round(lon * squash / degrees), round(lat / degrees))
