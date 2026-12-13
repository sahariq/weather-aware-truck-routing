from django.test import SimpleTestCase

from planner.risk import Risk, assess, rain_risk, severity, snow_risk, wind_risk
from planner.weather import Conditions

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Risk


class TableBoundaries(SimpleTestCase):
    def check(self, function, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(function(value), expected)

    def test_wind_for_a_light_load(self):
        self.check(
            lambda mph: wind_risk(mph, 10_000)[0],
            [
                (0, LOW), (24.9, LOW),
                (25, MODERATE), (34, MODERATE), (34.5, MODERATE), (34.9, MODERATE),
                (35, HIGH), (44, HIGH), (44.9, HIGH),
                (45, SEVERE), (54, SEVERE), (54.9, SEVERE),
                (55, NO_TRAVEL), (90, NO_TRAVEL),
            ],
        )  # fmt: skip

    def test_rain(self):
        self.check(
            rain_risk,
            [
                (0, LOW), (0.09, LOW),
                (0.10, MODERATE), (0.24, MODERATE),
                (0.25, HIGH), (0.49, HIGH),
                (0.50, SEVERE), (0.99, SEVERE), (1.00, SEVERE),
                (1.01, NO_TRAVEL),
            ],
        )  # fmt: skip

    def test_snow(self):
        self.check(
            snow_risk,
            [
                (0, LOW), (0.49, LOW),
                (0.5, MODERATE), (0.99, MODERATE),
                (1.0, HIGH), (1.99, HIGH),
                (2.0, SEVERE), (2.99, SEVERE), (3.0, SEVERE),
                (3.01, NO_TRAVEL),
            ],
        )  # fmt: skip


class LoadRules(SimpleTestCase):
    def test_load_limits_are_strictly_greater_than(self):
        cases = [
            # mph, load, risk, raised by load
            (34.9, 80_000, MODERATE, False),
            (35, 40_000, HIGH, False),
            (35, 40_001, SEVERE, True),
            (44.9, 40_001, SEVERE, True),
            (45, 30_000, SEVERE, False),
            (45, 30_001, NO_TRAVEL, True),
            (54.9, 30_001, NO_TRAVEL, True),
            (54.9, 30_000, SEVERE, False),
            (44.9, 30_001, HIGH, False),
            (55, 0, NO_TRAVEL, False),
            (55, 80_000, NO_TRAVEL, False),
        ]
        for mph, load, risk, raised in cases:
            with self.subTest(mph=mph, load=load):
                self.assertEqual(wind_risk(mph, load), (risk, raised))

    def test_load_does_not_change_rain_or_snow(self):
        result = assess(Conditions(10, 0.30, 1.2), 80_000)
        self.assertEqual((result.wind, result.rain, result.snow), (LOW, HIGH, HIGH))


class OverallRisk(SimpleTestCase):
    def test_worst_condition_wins(self):
        self.assertEqual(assess(Conditions(26, 0.0, 0.0), 0).overall, MODERATE)
        self.assertEqual(assess(Conditions(26, 0.3, 0.0), 0).overall, HIGH)
        self.assertEqual(assess(Conditions(26, 0.3, 2.5), 0).overall, SEVERE)

    def test_load_rule_is_applied_before_taking_the_worst(self):
        self.assertEqual(assess(Conditions(36, 0.3, 0), 45_000).overall, SEVERE)


class Severity(SimpleTestCase):
    def test_whole_part_always_matches_the_risk_level(self):
        for wind in (0, 24.9, 25, 34.9, 35, 44.9, 45, 54.9, 55, 80):
            for rain in (0, 0.09, 0.1, 0.25, 0.5, 1.0, 1.01):
                for snow in (0, 0.49, 0.5, 1, 2, 3.0, 3.01):
                    for load in (0, 30_001, 40_001):
                        conditions = Conditions(wind, rain, snow)
                        self.assertEqual(
                            int(severity(conditions, load)), assess(conditions, load).overall
                        )

    def test_shades_within_a_level(self):
        self.assertEqual(severity(Conditions(30, 0, 0), 0), 1.5)
        self.assertEqual(severity(Conditions(40, 0, 0), 45_000), 3.5)
