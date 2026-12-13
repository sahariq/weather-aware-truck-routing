"""Reading an hourly forecast at a moment in time."""

from dataclasses import dataclass

from .errors import UpstreamError

HOUR = 3600


@dataclass(frozen=True)
class Conditions:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Forecast:
    """Hourly values for one place. Index 0 is at `start` (unix seconds, UTC)."""

    timezone: str  # IANA name, for example "America/Chicago"
    start: int
    wind_mph: list[float | None]
    rain_in_hr: list[float | None]
    snow_in_hr: list[float | None]

    def at(self, moment: float) -> Conditions:
        """Conditions during the forecast hour that contains `moment` (unix seconds).

        Open-Meteo gives wind as an instant value on the hour, and rain and snow as the total
        for the hour that just ended. For an ETA of 14:20 that means: the stronger of the
        14:00 and 15:00 winds, and the rain and snow stamped 15:00 (they fell 14:00-15:00).

        Values are rounded to the precision shown on screen before any risk is decided, so the
        number a user sees always matches its risk level.
        """
        hour = int((moment - self.start) // HOUR)
        if hour < 0 or hour + 1 >= len(self.wind_mph):
            raise UpstreamError("weather_gap", "The forecast does not cover this whole trip.")
        values = (
            self.wind_mph[hour],
            self.wind_mph[hour + 1],
            self.rain_in_hr[hour + 1],
            self.snow_in_hr[hour + 1],
        )
        if None in values:
            # Never guess: missing weather must not look like good weather.
            raise UpstreamError(
                "weather_gap",
                "The weather service has gaps in its forecast for this trip. "
                "Try again later or pick an earlier departure.",
            )
        wind_now, wind_next, rain, snow = values
        return Conditions(
            wind_mph=round(max(wind_now, wind_next), 1),
            rain_in_hr=round(rain, 2),
            snow_in_hr=round(snow, 2),
        )
