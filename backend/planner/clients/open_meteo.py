"""Hourly forecasts from Open-Meteo (no key, free for non-commercial use)."""

from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from planner.errors import UpstreamError
from planner.geo import Point
from planner.weather import Forecast

from .http import get_json

LOCATIONS_PER_REQUEST = 100  # keeps the URL at a safe length
CACHE_SECONDS = 30 * 60


class OpenMeteoClient:
    def forecasts(self, points: list[Point], start: float, end: float) -> list[Forecast]:
        """One Forecast per (lon, lat) point, covering `start` to `end` (unix seconds)."""
        # Dates are local to each place, so a day either side covers every time zone.
        first_day = (datetime.fromtimestamp(start, UTC) - timedelta(days=1)).date().isoformat()
        last_day = (datetime.fromtimestamp(end, UTC) + timedelta(days=1)).date().isoformat()
        keys = [f"weather:{lon:.4f}:{lat:.4f}:{first_day}:{last_day}" for lon, lat in points]
        found = cache.get_many(keys)
        missing = [
            (key, point) for key, point in zip(keys, points, strict=True) if key not in found
        ]
        for i in range(0, len(missing), LOCATIONS_PER_REQUEST):
            batch = missing[i : i + LOCATIONS_PER_REQUEST]
            results = self._fetch([point for _, point in batch], first_day, last_day)
            fresh = {key: result for (key, _), result in zip(batch, results, strict=True)}
            cache.set_many(fresh, CACHE_SECONDS)
            found |= fresh
        return [found[key] for key in keys]

    def timezone_at(self, lon: float, lat: float) -> str:
        """IANA time zone name of a place."""
        key = f"timezone:{lon:.3f}:{lat:.3f}"
        name = cache.get(key)
        if name is None:
            _, body = get_json(
                "weather",
                f"{settings.OPEN_METEO_URL}/v1/forecast",
                {
                    "latitude": f"{lat:.4f}",
                    "longitude": f"{lon:.4f}",
                    "hourly": "wind_speed_10m",
                    "timezone": "auto",
                    "forecast_days": 1,
                },
            )
            if "timezone" not in body:
                raise UpstreamError("upstream_failed", "The local time zone could not be found.")
            name = body["timezone"]
            cache.set(key, name, 24 * 3600)
        return name

    @staticmethod
    def _fetch(points: list[Point], first_day: str, last_day: str) -> list[Forecast]:
        _, body = get_json(
            "weather",
            f"{settings.OPEN_METEO_URL}/v1/forecast",
            {
                "latitude": ",".join(f"{lat:.4f}" for _, lat in points),
                "longitude": ",".join(f"{lon:.4f}" for lon, _ in points),
                "hourly": "wind_speed_10m,rain,showers,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",  # applies to snowfall too (inches of snow depth)
                "timezone": "auto",
                "timeformat": "unixtime",
                "start_date": first_day,
                "end_date": last_day,
            },
        )
        results = body if isinstance(body, list) else [body]  # one location is not a list
        if len(results) != len(points) or "hourly" not in results[0]:
            raise UpstreamError("upstream_failed", "The weather service sent an unusable forecast.")
        return [_parse(result) for result in results]


def _parse(result: dict) -> Forecast:
    hourly = result["hourly"]
    return Forecast(
        timezone=result["timezone"],
        start=hourly["time"][0],
        wind_mph=hourly["wind_speed_10m"],
        # Open-Meteo splits liquid rain into large-scale "rain" and convective "showers".
        rain_in_hr=[
            None if rain is None or showers is None else rain + showers
            for rain, showers in zip(hourly["rain"], hourly["showers"], strict=True)
        ],
        snow_in_hr=hourly["snowfall"],
    )
