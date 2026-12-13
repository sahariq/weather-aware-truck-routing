from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from planner.errors import PlanError
from planner.plan import Place, localize, plan_trip

from . import fakes

CHICAGO = Place("Chicago", 41.8781, -87.6298)
DENVER = Place("Denver", 39.7392, -104.9903)
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)  # 6 AM in Chicago

FAKE_SERVICES = {
    "ROUTING_CLIENT": "planner.tests.fakes.FakeRouting",
    "WEATHER_CLIENT": "planner.tests.fakes.FakeWeather",
    "GEOCODING_CLIENT": "planner.tests.fakes.FakeGeocoding",
}


def plan(departure="2026-12-14T08:00", load=20_000, interval=50, now=NOW, to=DENVER):
    return plan_trip(CHICAGO, to, datetime.fromisoformat(departure), load, interval, now=now)


@override_settings(**FAKE_SERVICES)
class PlanTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_three_routes_best_first(self):
        result = plan()
        self.assertEqual(len(result["routes"]), 3)
        self.assertEqual(result["routes"][0]["id"], result["recommendation"]["route_id"])

    def test_departure_is_read_in_the_origins_time_zone(self):
        self.assertEqual(plan()["departure"], "2026-12-14T14:00:00+00:00")  # 8 AM CST

    def test_etas_and_local_zones_across_a_time_zone_line(self):
        route = next(r for r in plan()["routes"] if r["id"] == "A")
        first, second, last = (route["checkpoints"][i] for i in (0, 1, -1))
        self.assertEqual(first["eta"], "2026-12-14T14:00:00+00:00")
        self.assertEqual(second["eta"], "2026-12-14T14:50:00+00:00")  # 50 miles at 60 mph
        self.assertEqual(first["timezone"], "America/Chicago")
        self.assertEqual(last["timezone"], "America/Denver")
        drive = datetime.fromisoformat(last["eta"]) - datetime.fromisoformat(first["eta"])
        self.assertEqual(round(drive.total_seconds() / 60), route["minutes"])

    def test_miles_by_risk_add_up_to_the_route(self):
        for interval in (10, 25, 50):
            for route in plan(interval=interval)["routes"]:
                self.assertAlmostEqual(sum(route["miles_by_risk"]), route["distance_miles"], 6)

    def test_weather_is_taken_at_the_eta_not_at_departure(self):
        """It is calm everywhere until hour 5, then very windy everywhere."""

        class LateWind(fakes.FakeWeather):
            def forecasts(self, points, start, end):
                calm, hours = 24 + 5, 24 + 60
                first = int(start) - 24 * 3600
                wind = [5] * calm + [50] * (hours - calm)
                zeros = [0] * hours
                return [fakes.Forecast("America/Chicago", first, wind, zeros, zeros)] * len(points)

        with patch("planner.plan.clients.weather_client", LateWind):
            route = next(r for r in plan()["routes"] if r["id"] == "A")
        by_mile = {c["mile"]: c["risk"] for c in route["checkpoints"]}
        self.assertEqual(by_mile[200], 0)  # reached after 3 h 20 min
        self.assertEqual(by_mile[300], 3)  # reached after 5 h

    def test_load_weight_changes_the_result(self):
        light, heavy = plan(load=20_000), plan(load=45_000)
        self.assertGreater(
            max(r["average_risk"] for r in heavy["routes"]),
            max(r["average_risk"] for r in light["routes"]),
        )

    def test_do_not_travel_when_every_route_meets_no_travel_weather(self):
        result = plan(to=Place("Dallas", 32.7767, -96.7970))
        self.assertTrue(result["recommendation"]["do_not_travel"])
        self.assertTrue(all(route["miles_by_risk"][4] > 0 for route in result["routes"]))

    def test_heatmap_has_49_hours_and_agrees_with_the_first_checkpoint(self):
        result = plan()
        points = result["heatmap"]["points"]
        self.assertTrue(all(len(p["severity"]) == 49 for p in points))
        origin = result["routes"][0]["checkpoints"][0]
        self.assertEqual(int(points[origin["weather_index"]]["severity"][0]), origin["risk"])

    def test_routes_share_forecasts_where_they_share_road(self):
        result = plan()
        checkpoints = sum(len(r["checkpoints"]) for r in result["routes"])
        self.assertLess(len(result["heatmap"]["points"]), checkpoints)


@override_settings(**FAKE_SERVICES)
class RefusedTrips(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def assert_refused(self, code, **trip):
        with self.assertRaises(PlanError) as caught:
            plan(**trip)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_past_departure(self):
        error = self.assert_refused("departure_in_past", departure="2026-12-14T05:30")
        self.assertIn("6:00 AM CST", error.message)
        plan(departure="2026-12-14T05:50")  # within the grace period

    def test_departure_beyond_the_forecast(self):
        error = self.assert_refused("beyond_forecast", departure="2026-12-27T08:00")
        self.assertIn("Dec 26, 5:00 AM CST", error.message)
        plan(departure="2026-12-26T05:00")

    def test_a_trip_that_outlasts_the_forecast(self):
        slow = [fakes.make_route([CHICAGO.point, DENVER.point], mph=9)]
        with patch("planner.plan.find_route_options", return_value=slow):
            self.assert_refused("beyond_forecast", departure="2026-12-26T05:00")

    def test_same_place(self):
        self.assert_refused("same_place", to=CHICAGO)

    @override_settings(MAX_WEATHER_POINTS=20)
    def test_too_many_checkpoints(self):
        self.assertEqual(
            self.assert_refused("too_many_checkpoints", interval=10).field, "interval_miles"
        )


class DaylightSaving(SimpleTestCase):
    zone = ZoneInfo("America/Chicago")

    def test_skipped_hour_is_refused(self):
        with self.assertRaises(PlanError):
            localize(datetime(2027, 3, 14, 2, 30), self.zone)

    def test_repeated_hour_uses_the_first(self):
        self.assertEqual(
            localize(datetime(2026, 11, 1, 1, 30), self.zone).utcoffset(), timedelta(hours=-5)
        )


@override_settings(**FAKE_SERVICES)
class ApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def post(self, **changes):
        tomorrow = datetime.now(ZoneInfo("America/Chicago")) + timedelta(days=1)
        trip = {
            "origin": {"label": "Chicago", "lat": 41.8781, "lon": -87.6298},
            "destination": {"label": "Denver", "lat": 39.7392, "lon": -104.9903},
            "departure": tomorrow.strftime("%Y-%m-%dT12:00"),
            "load_lb": 20_000,
            "interval_miles": 25,
            **changes,
        }
        return self.client.post("/api/plan", trip, content_type="application/json")

    def test_plan(self):
        response = self.post()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()["routes"]), 3)

    def test_bad_input_names_the_field(self):
        for field, value in [
            ("origin", None),
            ("origin", {"label": "X", "lat": 120, "lon": 0}),
            ("origin", {"label": "X", "lat": "nan", "lon": 0}),
            ("departure", "tomorrow"),
            ("departure", "2026-12-14T08:00+05:00"),
            ("load_lb", -1),
            ("load_lb", "heavy"),
            ("interval_miles", 15),
        ]:
            with self.subTest(field=field, value=value):
                response = self.post(**{field: value})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["field"], field)

    def test_places_and_local_time(self):
        places = self.client.get("/api/places", {"q": "den"}).json()["places"]
        self.assertEqual(places[0]["label"], "Denver, Colorado")
        self.assertEqual(self.client.get("/api/places", {"q": "fail"}).status_code, 502)
        clock = self.client.get("/api/local-time", {"lat": 39.7, "lon": -105}).json()
        self.assertEqual(clock["timezone"], "America/Denver")

    def test_wrong_method_and_broken_json_keep_the_error_shape(self):
        self.assertEqual(self.client.get("/api/plan").status_code, 405)
        broken = self.client.post("/api/plan", "{", content_type="application/json")
        self.assertEqual(broken.status_code, 400)
        self.assertEqual(broken.json()["error"]["code"], "bad_request")

    def test_an_unexpected_failure_is_logged_but_not_shown(self):
        with (
            patch("planner.views.plan_trip", side_effect=KeyError("secret detail")),
            self.assertLogs("planner.views", "ERROR"),
        ):
            response = self.post()
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret detail", response.content.decode())

    def test_health(self):
        self.assertEqual(self.client.get("/api/health").json(), {"ok": True})

    def test_too_many_requests(self):
        for _ in range(20):
            self.post(interval_miles=0)
        response = self.post()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error"]["code"], "throttled")

    def test_a_made_up_address_does_not_dodge_the_limit(self):
        statuses = [
            self.client.post(
                "/api/plan",
                {},
                content_type="application/json",
                headers={"X-Forwarded-For": f"10.0.0.{number}"},
            ).status_code
            for number in range(21)
        ]
        self.assertEqual(statuses, [400] * 20 + [429])
