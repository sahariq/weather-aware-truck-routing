from django.core.cache import cache
from django.test import SimpleTestCase

from planner.errors import PlanError, UpstreamError
from planner.geo import interpolate, resample
from planner.route_options import (
    find_route_options,
    is_real_option,
    point_beside,
    shared_fraction,
    spur_start,
)

from .fakes import FakeRouting, make_route

START, END = (-95.0, 40.0), (-90.0, 40.0)
MIDDLE = interpolate(START, END, 0.5)
DIRECT = make_route([START, END])


def bent(offset, mph=60):
    return make_route([START, (MIDDLE[0], MIDDLE[1] + offset), END], mph=mph)


class ScriptedRouting:
    """Returns `offered` for the first call, then one entry of `detours` per call."""

    def __init__(self, offered, detours=()):
        self.offered, self.detours, self.calls = offered, list(detours), 0

    def routes(self, stops):
        self.calls += 1
        if len(stops) == 2:
            return self.offered
        result = self.detours.pop(0) if self.detours else DIRECT
        if isinstance(result, Exception):
            raise result
        return [result]


class RouteOptionTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def find(self, client):
        return find_route_options(client, START, END)

    def test_uses_the_services_own_alternatives_without_extra_calls(self):
        client = ScriptedRouting([DIRECT, bent(0.5), bent(-0.5)])
        self.assertEqual(len(self.find(client)), 3)
        self.assertEqual(client.calls, 1)

    def test_fills_the_gap_with_detours_when_only_one_is_offered(self):
        client = ScriptedRouting([DIRECT], [bent(0.8), bent(-0.8)])
        options = self.find(client)
        self.assertEqual(len(options), 3)
        times = [route.total_seconds for route in options]
        self.assertEqual(times, sorted(times))

    def test_rejects_near_copies_and_silly_detours(self):
        client = ScriptedRouting([DIRECT, bent(0.005)], [bent(0.8, mph=20), bent(0.8), DIRECT])
        options = self.find(client)
        self.assertEqual(len(options), 2)  # only the honest detour was added
        self.assertEqual(client.calls, 9)  # every point was tried before giving up

    def test_a_point_with_no_road_is_skipped(self):
        nowhere = PlanError("no_route", "")
        client = ScriptedRouting([DIRECT], [nowhere, bent(0.8), bent(-0.8)])
        self.assertEqual(len(self.find(client)), 3)

    def test_a_route_with_a_spur_is_asked_for_again_without_it(self):
        bend, town = (MIDDLE[0], 40.8), (MIDDLE[0], 41.0)
        spur = make_route([START, bend, town, bend, END])
        client = ScriptedRouting([DIRECT, bent(-0.8)], [spur, bent(0.8)])
        options = self.find(client)
        self.assertEqual((len(options), client.calls), (3, 3))
        self.assertNotIn(spur, options)

    def test_results_are_cached_unless_the_service_failed(self):
        client = ScriptedRouting([DIRECT], [UpstreamError("x", "")])
        self.find(client)
        before = client.calls
        self.find(client)
        self.assertGreater(client.calls, before)  # a failure was not remembered
        after = client.calls
        self.find(client)
        self.assertEqual(client.calls, after)  # a clean answer was

    def test_fake_service_used_in_browser_tests_gives_three(self):
        self.assertEqual(len(self.find(FakeRouting())), 3)


class SimilarityTests(SimpleTestCase):
    def test_shared_fraction(self):
        self.assertEqual(shared_fraction(DIRECT, DIRECT), 1)
        self.assertLess(shared_fraction(bent(0.8), DIRECT), 0.15)
        half = make_route([START, MIDDLE, (MIDDLE[0] + 1, 41.0), END])
        self.assertAlmostEqual(shared_fraction(half, DIRECT), 0.45, delta=0.1)

    def test_time_limit(self):
        self.assertTrue(is_real_option(bent(0.8, mph=45), [DIRECT]))
        self.assertFalse(is_real_option(bent(0.8, mph=38), [DIRECT]))

    def test_doubling_back(self):
        town = (MIDDLE[0], MIDDLE[1] + 0.1)
        lon, lat = spur_start(make_route([START, MIDDLE, town, MIDDLE, END]))
        self.assertAlmostEqual(lon, MIDDLE[0], places=2)
        self.assertAlmostEqual(lat, MIDDLE[1], places=2)
        self.assertIsNone(spur_start(bent(0.8)))

    def test_points_go_to_both_sides(self):
        left, right = point_beside(DIRECT, 0.5, 0.15), point_beside(DIRECT, 0.5, -0.15)
        self.assertGreater(left[1], 40.2)
        self.assertLess(right[1], 39.8)


class DegenerateRoutes(SimpleTestCase):
    """Shapes that would otherwise ask for endless points."""

    def setUp(self):
        cache.clear()

    def test_both_ends_on_the_same_spot_is_refused(self):
        client = ScriptedRouting([make_route([START, START])])
        with self.assertRaises(PlanError) as caught:
            find_route_options(client, START, END)
        self.assertEqual(caught.exception.code, "same_place")
        self.assertEqual(client.calls, 1)

    def test_long_loop_back_to_the_start_still_gets_a_point(self):
        loop = make_route([START, END, START])
        self.assertEqual(len(point_beside(loop, 0.5, 0.15)), 2)

    def test_spacing_must_be_positive(self):
        for spacing in (0, -1):
            with self.subTest(spacing), self.assertRaises(ValueError):
                resample([START, END], spacing)
