from django.test import SimpleTestCase

from planner.checkpoints import place_checkpoints

from .fakes import make_route


def straight_route(miles, mph=60):
    degrees = miles / 69.0933  # miles in one degree of latitude with our earth radius
    return make_route([(-95.0, 35.0), (-95.0, 35.0 + degrees)], mph=mph)


class CheckpointTests(SimpleTestCase):
    def test_miles_and_coverage_with_a_partial_last_stretch(self):
        checkpoints = place_checkpoints(straight_route(120), 50)
        self.assertEqual([c.mile for c in checkpoints], [0, 50, 100, 120])
        self.assertEqual([c.covers_miles for c in checkpoints], [25, 50, 35, 10])

    def test_no_extra_checkpoint_when_the_interval_divides_exactly(self):
        checkpoints = place_checkpoints(straight_route(100), 50)
        self.assertEqual([c.mile for c in checkpoints], [0, 50, 100])

    def test_trip_shorter_than_the_interval_still_has_both_ends(self):
        checkpoints = place_checkpoints(straight_route(7.3), 10)
        self.assertEqual([c.mile for c in checkpoints], [0, 7.3])
        self.assertAlmostEqual(sum(c.covers_miles for c in checkpoints), 7.3)

    def test_coverage_always_adds_up_to_the_route_length(self):
        for length in (7.3, 99.97, 100.04, 333.3, 1005.1):
            for interval in (10, 25, 50):
                with self.subTest(length=length, interval=interval):
                    route = straight_route(length)
                    covered = sum(c.covers_miles for c in place_checkpoints(route, interval))
                    self.assertAlmostEqual(covered, round(route.total_miles, 1), places=6)

    def test_eta_seconds_follow_the_road_speed_not_a_flat_average(self):
        # 60 miles at 60 mph, then 60 miles at 30 mph.
        fast, slow = straight_route(60), straight_route(60, mph=30)
        route = type(fast)(
            path=fast.path + [(x, y + 60 / 69.0933) for x, y in slow.path[1:]],
            miles=fast.miles + [fast.miles[-1] + m for m in slow.miles[1:]],
            seconds=fast.seconds + [fast.seconds[-1] + s for s in slow.seconds[1:]],
            roads=[],
        )
        hours = [round(c.seconds / 3600, 2) for c in place_checkpoints(route, 50)]
        self.assertEqual(hours, [0, 0.83, 2.33, 3.0])

    def test_stretches_join_up_with_no_gaps(self):
        checkpoints = place_checkpoints(straight_route(120), 25)
        for before, after in zip(checkpoints, checkpoints[1:], strict=False):
            self.assertEqual(before.path[-1], after.path[0])
