"""Browser tests run the real app with made-up routing, weather and places."""

import os

os.environ.setdefault("DJANGO_DEBUG", "true")

from .settings import *  # noqa: E402, F403

ROUTING_CLIENT = "planner.tests.fakes.FakeRouting"
WEATHER_CLIENT = "planner.tests.fakes.FakeWeather"
GEOCODING_CLIENT = "planner.tests.fakes.FakeGeocoding"
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"plan": None, "lookup": None}  # noqa: F405
