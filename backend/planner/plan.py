"""Putting a trip plan together: routes, then checkpoints, then weather, then risk, then ranking."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings

from . import clients
from .checkpoints import Checkpoint, place_checkpoints
from .errors import PlanError
from .geo import Point, distance_miles
from .recommend import recommend, score_route
from .risk import Risk, assess, severity
from .route_options import WANTED_ROUTES, find_route_options
from .weather import HOUR, Forecast

FORECAST_DAYS = 14  # Open-Meteo goes to 16; the last days are kept as a margin for time zones
HEATMAP_HOURS = 48
DEPARTED_GRACE = timedelta(minutes=15)  # time to fill in the form when leaving "now"
WEATHER_CELL_DEGREES = 0.05  # checkpoints within about 2 miles share one forecast


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float

    @property
    def point(self) -> Point:
        return (self.lon, self.lat)


def plan_trip(
    origin: Place,
    destination: Place,
    departure: datetime,
    load_lb: int,
    interval_miles: int,
    now: datetime | None = None,
) -> dict:
    """Build the full plan. `departure` is a wall-clock time at the origin, with no time zone."""
    now = now or datetime.now(UTC)
    if distance_miles(origin.point, destination.point) < 1:
        raise PlanError(
            "same_place", "Origin and destination are the same place.", field="destination"
        )
    weather = clients.weather_client()
    origin_zone = ZoneInfo(weather.timezone_at(*origin.point))
    departure = localize(departure, origin_zone)
    _check_departure(departure, now, timedelta(0))

    routes = find_route_options(clients.routing_client(), origin.point, destination.point)
    longest = timedelta(seconds=routes[-1].total_seconds)
    _check_departure(departure, now, longest)

    route_checkpoints = [place_checkpoints(route, interval_miles) for route in routes]
    places, place_index = _weather_places(route_checkpoints)
    if len(places) > settings.MAX_WEATHER_POINTS:
        raise PlanError(
            "too_many_checkpoints",
            f"Checking every {interval_miles} miles on a trip this long needs {len(places)} "
            f"forecasts, more than the free weather service allows at once "
            f"({settings.MAX_WEATHER_POINTS}). Choose a wider checkpoint spacing.",
            field="interval_miles",
        )
    start = departure.timestamp()
    end = start + max(longest.total_seconds(), HEATMAP_HOURS * HOUR) + HOUR
    forecasts = weather.forecasts(places, start, end)

    route_data, scores = {}, []
    for route_id, route, checkpoints in zip("ABC", routes, route_checkpoints, strict=False):
        rows = []
        for checkpoint in checkpoints:
            index = place_index[_cell(checkpoint.point)]
            rows.append(_checkpoint_row(checkpoint, index, forecasts[index], start, load_lb))
        stretches = [(Risk(row["risk"]), row["covers_miles"]) for row in rows]
        score = score_route(route_id, stretches, route.total_seconds)
        scores.append(score)
        route_data[route_id] = {
            "id": route_id,
            "roads": route.roads,
            "distance_miles": round(route.total_miles, 1),
            "minutes": score.minutes,
            "arrival": rows[-1]["eta"],
            "arrival_timezone": rows[-1]["timezone"],
            "miles_by_risk": [score.miles[risk] for risk in Risk],
            "average_risk": score.average_risk,
            "worst_risk": max(row["risk"] for row in rows),
            "checkpoints": rows,
        }

    ranked, recommendation = recommend(scores)
    return {
        "origin": {"label": origin.label, "lat": origin.lat, "lon": origin.lon},
        "destination": {
            "label": destination.label,
            "lat": destination.lat,
            "lon": destination.lon,
        },
        "departure": departure.astimezone(UTC).isoformat(),
        "timezone": origin_zone.key,
        "load_lb": load_lb,
        "interval_miles": interval_miles,
        "routes": [route_data[score.route_id] for score in ranked],
        "routes_wanted": WANTED_ROUTES,
        "recommendation": recommendation,
        "heatmap": _heatmap(places, forecasts, start, load_lb),
    }


def localize(wall_time: datetime, zone: ZoneInfo) -> datetime:
    """Attach the origin's time zone, refusing times the clocks skip in spring.

    When clocks go back an hour happens twice; the first one is used.
    """
    local = wall_time.replace(tzinfo=zone)
    if local.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != wall_time:
        raise PlanError(
            "time_does_not_exist",
            "That time is skipped when the clocks go forward. Choose an hour later.",
            field="departure",
        )
    return local


def _check_departure(departure: datetime, now: datetime, longest_drive: timedelta) -> None:
    if departure < now - DEPARTED_GRACE:
        local_now = now.astimezone(departure.tzinfo)
        raise PlanError(
            "departure_in_past",
            f"That departure has passed. It is now {_clock(local_now)} at the origin.",
            field="departure",
        )
    needed = max(longest_drive, timedelta(hours=HEATMAP_HOURS)) + timedelta(hours=1)
    latest = now + timedelta(days=FORECAST_DAYS) - needed
    if departure > latest:
        raise PlanError(
            "beyond_forecast",
            "The weather forecast does not reach far enough for that departure. "
            f"Leave by {_clock(latest.astimezone(departure.tzinfo))} or earlier.",
            field="departure",
        )


def _clock(moment: datetime) -> str:
    return f"{moment:%b} {moment.day}, {moment.hour % 12 or 12}:{moment:%M %p %Z}"


def _cell(point: Point) -> tuple[int, int]:
    return tuple(math.floor(value / WEATHER_CELL_DEGREES) for value in point)


def _weather_places(
    route_checkpoints: list[list[Checkpoint]],
) -> tuple[list[Point], dict[tuple[int, int], int]]:
    """The distinct places that need a forecast. Routes often share their first and last miles."""
    places, index = [], {}
    for checkpoints in route_checkpoints:
        for checkpoint in checkpoints:
            cell = _cell(checkpoint.point)
            if cell not in index:
                index[cell] = len(places)
                places.append(checkpoint.point)
    return places, index


def _checkpoint_row(
    checkpoint: Checkpoint, weather_index: int, forecast: Forecast, start: float, load_lb: int
) -> dict:
    """Weather and risk at one checkpoint, at the moment the truck gets there."""
    eta = start + checkpoint.seconds
    conditions = forecast.at(eta)
    assessment = assess(conditions, load_lb)
    return {
        "mile": checkpoint.mile,
        "lon": round(checkpoint.point[0], 5),
        "lat": round(checkpoint.point[1], 5),
        "eta": datetime.fromtimestamp(eta, UTC).isoformat(timespec="seconds"),
        "timezone": forecast.timezone,
        "covers_miles": checkpoint.covers_miles,
        "wind_mph": conditions.wind_mph,
        "rain_in_hr": conditions.rain_in_hr,
        "snow_in_hr": conditions.snow_in_hr,
        "wind_risk": assessment.wind,
        "rain_risk": assessment.rain,
        "snow_risk": assessment.snow,
        "wind_raised_by_load": assessment.wind_raised_by_load,
        "risk": assessment.overall,
        "weather_index": weather_index,
        "path": [[round(lon, 5), round(lat, 5)] for lon, lat in checkpoint.path],
    }


def _heatmap(places: list[Point], forecasts: list[Forecast], start: float, load_lb: int) -> dict:
    """Severity at every place for each hour from departure to 48 hours later."""
    return {
        "hours": HEATMAP_HOURS,
        "points": [
            {
                "lon": round(lon, 5),
                "lat": round(lat, 5),
                "severity": [
                    severity(forecast.at(start + hour * HOUR), load_lb)
                    for hour in range(HEATMAP_HOURS + 1)
                ],
            }
            for (lon, lat), forecast in zip(places, forecasts, strict=True)
        ],
    }
