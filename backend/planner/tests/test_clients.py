"""The clients against recorded-style responses. No test touches the network."""

from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from planner.clients.open_meteo import OpenMeteoClient
from planner.clients.osrm import OsrmClient
from planner.clients.photon import PhotonClient
from planner.errors import PlanError, UpstreamError

GET = "planner.clients.http.requests.get"


def reply(body, status=200):
    return Mock(status_code=status, json=Mock(return_value=body))


def weather_body(timezone="America/Denver"):
    return {
        "timezone": timezone,
        "hourly": {
            "time": [7200, 10800],
            "wind_speed_10m": [10, 12],
            "rain": [0.1, None],
            "showers": [0.05, 0.0],
            "snowfall": [0.0, 1.2],
        },
    }


class OpenMeteoTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_batches_places_and_caches_them(self):
        points = [(-100 - i / 10, 40.0) for i in range(150)]
        with patch(GET) as get:
            get.side_effect = [reply([weather_body()] * 100), reply([weather_body()] * 50)]
            first = OpenMeteoClient().forecasts(points, 86400 * 10, 86400 * 12)
            again = OpenMeteoClient().forecasts(points, 86400 * 10, 86400 * 12)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(len(first), 150)
        self.assertEqual(first, again)

    def test_asks_for_brief_units_and_pads_dates_for_time_zones(self):
        with patch(GET, return_value=reply(weather_body())) as get:
            OpenMeteoClient().forecasts([(-105.0, 39.7)], 86400 * 10, 86400 * 12)
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["wind_speed_unit"], "mph")
        self.assertEqual(params["precipitation_unit"], "inch")
        self.assertEqual(params["latitude"], "39.7000")
        self.assertEqual((params["start_date"], params["end_date"]), ("1970-01-10", "1970-01-14"))

    def test_rain_includes_showers_and_gaps_stay_gaps(self):
        with patch(GET, return_value=reply(weather_body())):
            [forecast] = OpenMeteoClient().forecasts([(-105.0, 39.7)], 86400, 86400)
        self.assertAlmostEqual(forecast.rain_in_hr[0], 0.15)
        self.assertIsNone(forecast.rain_in_hr[1])
        self.assertEqual(forecast.start, 7200)

    def test_failures_become_clear_errors(self):
        for response, code in [
            (reply({}, 429), "rate_limited"),
            (reply({}, 503), "upstream_failed"),
            (reply({"error": True, "reason": "bad"}, 400), "upstream_failed"),
        ]:
            with self.subTest(code=code), patch(GET, return_value=response):
                with self.assertRaises(UpstreamError) as caught:
                    OpenMeteoClient().forecasts([(-105.0, 39.7)], 0, 1)
                self.assertEqual(caught.exception.code, code)

    def test_time_zone_is_looked_up_once(self):
        with patch(GET, return_value=reply({"timezone": "America/Denver"})) as get:
            names = [OpenMeteoClient().timezone_at(-105, 39.7) for _ in range(2)]
        self.assertEqual((names, get.call_count), (["America/Denver"] * 2, 1))
        with patch(GET, return_value=reply({})), self.assertRaises(UpstreamError):
            OpenMeteoClient().timezone_at(-90, 39.7)

    def test_timeout(self):
        with (
            patch(GET, side_effect=requests.Timeout),
            self.assertLogs("planner.clients.http", "WARNING"),
            self.assertRaises(UpstreamError),
        ):
            OpenMeteoClient().timezone_at(-105, 39.7)


def osrm_body(snap=10):
    return {
        "code": "Ok",
        "waypoints": [{"distance": 5}, {"distance": snap}],
        "routes": [
            {
                "duration": 330,
                "geometry": {"coordinates": [[-95, 40], [-95, 40.1], [-95, 40.2]]},
                "legs": [
                    {
                        "annotation": {"distance": [1609.344, 3218.688], "duration": [100, 200]},
                        "steps": [
                            {"ref": "I 80 Expr; US 6", "name": "Interstate", "distance": 4000},
                            {"name": "Main Street", "distance": 800},
                        ],
                    }
                ],
            }
        ],
    }


@patch("planner.clients.osrm.SECONDS_BETWEEN_REQUESTS", 0)
class OsrmTests(SimpleTestCase):
    def route(self, body):
        with patch(GET, return_value=reply(body)) as get:
            return OsrmClient().routes([(-95, 40), (-95, 40.2)])[0], get

    def test_reads_distance_time_and_roads(self):
        route, get = self.route(osrm_body())
        self.assertEqual([round(m, 3) for m in route.miles], [0, 1, 3])
        self.assertEqual(route.roads, ["I 80", "Main Street"])
        self.assertEqual(get.call_args.kwargs["params"]["alternatives"], 3)

    def test_time_lost_at_turns_is_spread_so_the_total_matches(self):
        route, _ = self.route(osrm_body())
        self.assertEqual([round(s) for s in route.seconds], [0, 110, 330])

    @override_settings(TRUCK_TIME_FACTOR=1.2)
    def test_truck_factor(self):
        self.assertAlmostEqual(self.route(osrm_body())[0].total_seconds, 396)

    def test_problems_are_explained(self):
        with self.assertRaises(PlanError) as caught:
            self.route({"code": "NoRoute"})
        self.assertEqual(caught.exception.code, "no_route")
        with self.assertRaises(PlanError) as caught:
            self.route(osrm_body(snap=50_000))
        self.assertEqual(caught.exception.field, "destination")

    def test_unusable_answers_are_service_errors(self):
        mismatched = osrm_body()
        mismatched["routes"][0]["geometry"]["coordinates"].pop()
        for body in ({"code": "InvalidQuery"}, mismatched):
            with self.assertRaises(UpstreamError):
                self.route(body)

    def test_a_point_on_the_way_is_passed_without_a_u_turn(self):
        with patch(GET, return_value=reply(osrm_body())) as get:
            OsrmClient().routes([(-95, 40), (-95, 40.1), (-95, 40.2)])
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["continue_straight"], "true")
        self.assertNotIn("alternatives", params)

    def test_requests_are_spaced_out(self):
        with (
            patch("planner.clients.osrm.SECONDS_BETWEEN_REQUESTS", 5),
            patch("planner.clients.osrm.time.sleep") as sleep,
        ):
            self.route(osrm_body())
            self.route(osrm_body())
        self.assertGreater(sleep.call_args.args[0], 4)


class PhotonTests(SimpleTestCase):
    def test_city_comes_first_only_when_it_starts_the_search(self):
        def feature(name, value):
            properties = {"name": name, "osm_value": value, "countrycode": "US"}
            return {"properties": properties, "geometry": {"coordinates": [-74, 40.7]}}

        body = {"features": [feature("New York City Ballet", "ngo"), feature("New York", "city")]}
        for text, first in [
            ("New York City", "New York"),
            ("Ballet, New York", "New York City Ballet"),
        ]:
            cache.clear()
            with self.subTest(text), patch(GET, return_value=reply(body)):
                self.assertEqual(PhotonClient().search(text)[0]["label"], first)

    def test_labels_filters_and_removes_duplicates(self):
        cache.clear()

        def place(country="US", **properties):
            return {
                "properties": {"countrycode": country, **properties},
                "geometry": {"coordinates": [-105, 39.7]},
            }

        body = {
            "features": [
                place(name="Denver", state="Colorado"),
                place(name="Denver", state="Colorado"),
                place(housenumber="10", street="Main St", city="Tulsa", state="Oklahoma"),
                place(name="New York", state="New York"),
                place("CA", name="Calgary", state="Alberta"),
                place("FR", name="Paris"),
            ]
        }
        with patch(GET, return_value=reply(body)):
            labels = [p["label"] for p in PhotonClient().search("x")]
        self.assertEqual(
            labels,
            [
                "Denver, Colorado",
                "10 Main St, Tulsa, Oklahoma",
                "New York, New York",
                "Calgary, Alberta, CA",
            ],
        )

    def test_failure_log_leaves_out_what_the_user_searched(self):
        cache.clear()
        error = requests.ConnectionError("https://photon.example/api/?q=12+Secret+Street")
        with (
            patch(GET, side_effect=error),
            self.assertLogs("planner.clients.http", "WARNING") as logs,
            self.assertRaises(UpstreamError),
        ):
            PhotonClient().search("12 Secret Street")
        self.assertNotIn("Secret", "".join(logs.output))
        self.assertIn("ConnectionError", logs.output[0])
