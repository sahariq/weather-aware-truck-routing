"""The brief's risk table and load rules. Nothing else in the project decides risk.

How edges are read:
- A band runs from its lower limit up to, but not including, the next band's lower limit.
  So 34.5 mph, which falls between "25-34" and "35-44", is still Moderate.
- Where two bands share an edge (0.25 in/hr rain is in both Moderate and High) the value
  belongs to the higher, safer band.
- The exception is where the table itself uses ">": exactly 1.00 in/hr of rain and exactly
  3.0 in/hr of snow are Severe, and only more than that is No Travel.
"""

from dataclasses import dataclass
from enum import IntEnum

from .weather import Conditions


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Lower limits of Moderate, High, Severe and No Travel.
WIND_LIMITS = (25, 35, 45, 55)  # mph
RAIN_LIMITS = (0.10, 0.25, 0.50, 1.00)  # inches per hour
SNOW_LIMITS = (0.5, 1.0, 2.0, 3.0)  # inches per hour

LOAD_LIMIT_SEVERE_WIND = 30_000  # lb. Above this, 45-54 mph is No Travel.
LOAD_LIMIT_HIGH_WIND = 40_000  # lb. Above this, 35-44 mph is Severe.


@dataclass(frozen=True)
class Assessment:
    wind: Risk
    rain: Risk
    snow: Risk
    wind_raised_by_load: bool

    @property
    def overall(self) -> Risk:
        """A checkpoint is as risky as its worst condition."""
        return max(self.wind, self.rain, self.snow)


def wind_risk(mph: float, load_lb: int) -> tuple[Risk, bool]:
    """Return (risk, whether the load rules raised it)."""
    base = _band(mph, WIND_LIMITS)
    if base == Risk.SEVERE and load_lb > LOAD_LIMIT_SEVERE_WIND:
        return Risk.NO_TRAVEL, True
    if base == Risk.HIGH and load_lb > LOAD_LIMIT_HIGH_WIND:
        return Risk.SEVERE, True
    return base, False


def rain_risk(inches_per_hour: float) -> Risk:
    return _band(inches_per_hour, RAIN_LIMITS, top_is_exclusive=True)


def snow_risk(inches_per_hour: float) -> Risk:
    return _band(inches_per_hour, SNOW_LIMITS, top_is_exclusive=True)


def assess(conditions: Conditions, load_lb: int) -> Assessment:
    wind, raised = wind_risk(conditions.wind_mph, load_lb)
    return Assessment(
        wind=wind,
        rain=rain_risk(conditions.rain_in_hr),
        snow=snow_risk(conditions.snow_in_hr),
        wind_raised_by_load=raised,
    )


def severity(conditions: Conditions, load_lb: int) -> float:
    """Risk as a decimal for the heatmap, for example 1.5 is halfway through Moderate.

    The whole part is always the official risk level, so the heatmap cannot disagree with the
    table. The decimal part only shades the colour within a level.
    """
    assessment = assess(conditions, load_lb)
    return max(
        _shade(assessment.wind, conditions.wind_mph, WIND_LIMITS),
        _shade(assessment.rain, conditions.rain_in_hr, RAIN_LIMITS),
        _shade(assessment.snow, conditions.snow_in_hr, SNOW_LIMITS),
    )


def _band(value: float, limits: tuple, top_is_exclusive: bool = False) -> Risk:
    if top_is_exclusive and value == limits[-1]:
        return Risk.SEVERE
    return Risk(sum(value >= limit for limit in limits))


def _shade(risk: Risk, value: float, limits: tuple) -> float:
    if risk == Risk.NO_TRAVEL:
        return float(Risk.NO_TRAVEL)
    edges = (0, *limits)
    band = min(sum(value >= limit for limit in limits), len(limits) - 1)
    progress = (value - edges[band]) / (edges[band + 1] - edges[band])
    return round(risk + min(max(progress, 0), 0.99), 2)
