"""External services, each behind one small class so it can be swapped in settings."""

from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string

from planner.geo import Point
from planner.weather import Forecast

from .osrm import RoadRoute


class RoutingClient(Protocol):
    def routes(self, stops: list[Point]) -> list[RoadRoute]: ...


class WeatherClient(Protocol):
    def forecasts(self, points: list[Point], start: float, end: float) -> list[Forecast]: ...

    def timezone_at(self, lon: float, lat: float) -> str: ...


class GeocodingClient(Protocol):
    def search(self, text: str) -> list[dict]: ...


def routing_client() -> RoutingClient:
    return import_string(settings.ROUTING_CLIENT)()


def weather_client() -> WeatherClient:
    return import_string(settings.WEATHER_CLIENT)()


def geocoding_client() -> GeocodingClient:
    return import_string(settings.GEOCODING_CLIENT)()
