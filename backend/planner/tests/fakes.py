"""Stand-ins for the three external services. Used by the unit tests and the browser tests."""

from planner.clients.osrm import RoadRoute
from planner.geo import distance_miles, interpolate
from planner.weather import HOUR, Forecast

PLACES = [
    {"label": "Chicago, Illinois", "lat": 41.8781, "lon": -87.6298},
    {"label": "Denver, Colorado", "lat": 39.7392, "lon": -104.9903},
    {"label": "Des Moines, Iowa", "lat": 41.5868, "lon": -93.6250},
    {"label": "Omaha, Nebraska", "lat": 41.2565, "lon": -95.9345},
    {"label": "Dallas, Texas", "lat": 32.7767, "lon": -96.7970},
]


def make_route(corners, mph=60, roads=("I 80",)):
    """A route through `corners` with a point about every mile, driven at a steady speed."""
    path, miles = [corners[0]], [0.0]
    for a, b in zip(corners, corners[1:], strict=False):
        length = distance_miles(a, b)
        pieces = max(int(length), 1)
        for i in range(1, pieces + 1):
            path.append(interpolate(a, b, i / pieces))
            miles.append(miles[-1] + length / pieces)
    return RoadRoute(path, miles, [m / mph * HOUR for m in miles], list(roads))


class FakeRouting:
    """Offers two alternatives, so the third has to be found through an extra point."""

    def routes(self, stops):
        if len(stops) > 2:
            return [make_route(stops, mph=57, roads=("US 36", "I 70"))]
        start, end = stops
        middle = interpolate(start, end, 0.5)
        north = (middle[0], middle[1] + 1.6)
        return [
            make_route([start, middle, end], mph=60, roads=("I 80", "I 76")),
            make_route([start, north, end], mph=60, roads=("I 90", "I 25")),
        ]


class FakeGeocoding:
    def search(self, text, limit=5):
        if "fail" in text.lower():
            from planner.errors import UpstreamError

            raise UpstreamError("upstream_failed", "Could not reach the place search service.")
        return [p for p in PLACES if text.lower() in p["label"].lower()][:limit]


def steady(wind=10.0, rain=0.0, snow=0.0, timezone="America/Chicago", start=0, hours=1200):
    return Forecast(timezone, start, [wind] * hours, [rain] * hours, [snow] * hours)


class FakeWeather:
    """A storm that starts over western Nebraska and moves east at about 25 mph.

    South of latitude 35 there is a steady 60 mph wind, so every route to Dallas is No Travel.
    """

    def timezone_at(self, lon, lat):
        return "America/Denver" if lon < -101 else "America/Chicago"

    def forecasts(self, points, start, end):
        first = int(start // HOUR) * HOUR - 24 * HOUR
        hours = int((end - first) // HOUR) + 3
        return [self._forecast(point, first, start, hours) for point in points]

    def _forecast(self, point, first, start, hours):
        lon, lat = point
        wind, rain, snow = [], [], []
        for hour in range(hours):
            since_departure = (first + hour * HOUR - start) / HOUR
            centre = (-101.0 + 0.45 * since_departure, 41.6)
            strength = max(0.0, 1 - distance_miles(point, centre) / 260)
            wind.append(60.0 if lat < 35 else round(8 + 44 * strength, 1))
            rain.append(round(0.6 * strength**2, 3) if lon > -98 else 0.0)
            snow.append(round(1.8 * strength**2, 3) if lon <= -98 else 0.0)
        return Forecast(self.timezone_at(lon, lat), first, wind, rain, snow)
