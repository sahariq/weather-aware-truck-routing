"""Plan real trips against the live services and check the results add up.

Run from the backend folder: uv run python live_check.py
It makes roughly 25 routing requests, one a second, and a few weather requests.
"""

import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", "true")

import django  # noqa: E402

django.setup()

from planner import clients  # noqa: E402
from planner.plan import Place, plan_trip  # noqa: E402
from planner.risk import Risk  # noqa: E402

TRIPS = [
    ("Chicago, IL", "Denver, CO", 35_000, 25, 6),
    ("Dallas, TX", "Houston, TX", 45_000, 10, 24),
    ("Seattle, WA", "Denver, CO", 42_000, 50, 12),
    ("New York, NY", "Boston, MA", 20_000, 10, 30),
    ("Buffalo, NY", "Syracuse, NY", 44_000, 10, 3),
    ("Los Angeles, CA", "San Diego, CA", 10_000, 10, 48),
]


def find(text):
    return Place(**clients.geocoding_client().search(text)[0])


def main():
    for start, end, load, interval, hours_ahead in TRIPS:
        origin, destination = find(start), find(end)
        zone = ZoneInfo(clients.weather_client().timezone_at(*origin.point))
        departure = datetime.now(zone) + timedelta(hours=hours_ahead)
        departure = departure.replace(minute=0, second=0, microsecond=0, tzinfo=None)
        began = time.monotonic()
        plan = plan_trip(origin, destination, departure, load, interval)
        took = time.monotonic() - began
        print(f"\n{origin.label} to {destination.label}, {departure:%a %H:%M} {zone.key}")
        print(f"  {load:,} lb, every {interval} mi, planned in {took:.1f} s")
        for route in plan["routes"]:
            covered = sum(c["covers_miles"] for c in route["checkpoints"])
            assert abs(covered - route["distance_miles"]) < 0.01, "miles do not add up"
            etas = [c["eta"] for c in route["checkpoints"]]
            assert etas == sorted(etas), "ETAs go backwards"
            mph = route["distance_miles"] / route["minutes"] * 60
            print(
                f"  {route['id']} {'/'.join(route['roads']):<24} {route['distance_miles']:7.1f} mi "
                f"{route['minutes'] / 60:5.1f} h ({mph:.0f} mph)  avg {route['average_risk']:.2f}  "
                f"worst {Risk(route['worst_risk']).name:<9} miles by risk {route['miles_by_risk']}"
            )
        advice = plan["recommendation"]
        take = f"Take Route {advice['route_id']}"
        print("  DO NOT TRAVEL" if advice["do_not_travel"] else f"  {take}")
        for text in [reason["text"] for reason in advice["reasons"]] + [advice["tradeoff"]]:
            if text:
                print(f"    {text}")


if __name__ == "__main__":
    main()
