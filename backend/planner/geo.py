"""Small geometry helpers. Points are (lon, lat) tuples, the order GeoJSON and OSRM use."""

import math

EARTH_RADIUS_MILES = 3958.8
METERS_PER_MILE = 1609.344

Point = tuple[float, float]


def distance_miles(a: Point, b: Point) -> float:
    """Great-circle distance between two points."""
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def interpolate(a: Point, b: Point, fraction: float) -> Point:
    return (a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction)


def simplify(path: list[Point], tolerance: float = 0.0004) -> list[Point]:
    """Ramer-Douglas-Peucker: drop points that sit within `tolerance` degrees of a straight line.

    The default is about 40 metres, which is invisible at the zoom levels a trip is viewed at.
    """
    if len(path) < 3:
        return list(path)
    keep = {0, len(path) - 1}
    pending = [(0, len(path) - 1)]
    while pending:
        start, end = pending.pop()
        farthest, farthest_distance = None, tolerance
        for i in range(start + 1, end):
            d = _distance_to_segment(path[i], path[start], path[end])
            if d > farthest_distance:
                farthest, farthest_distance = i, d
        if farthest is not None:
            keep.add(farthest)
            pending += [(start, farthest), (farthest, end)]
    return [path[i] for i in sorted(keep)]


def _distance_to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_squared))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def resample(path: list[Point], spacing_miles: float) -> list[Point]:
    """Points at an even spacing along a path, plus its two ends."""
    if spacing_miles <= 0:
        raise ValueError("spacing_miles must be more than 0")
    points, until_next = [path[0]], spacing_miles
    for a, b in zip(path, path[1:], strict=False):
        length, position = distance_miles(a, b), 0.0
        while length - position >= until_next:
            position += until_next
            points.append(interpolate(a, b, position / length))
            until_next = spacing_miles
        until_next -= length - position
    points.append(path[-1])
    return points
