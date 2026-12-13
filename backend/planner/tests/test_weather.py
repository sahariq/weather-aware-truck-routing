from django.test import SimpleTestCase

from planner.errors import UpstreamError
from planner.weather import Forecast

H = 3600


class ReadingTheForecast(SimpleTestCase):
    def setUp(self):
        self.forecast = Forecast(
            "America/Chicago",
            start=1000 * H,
            wind_mph=[10, 20, 15, 12],
            rain_in_hr=[0.9, 0.1, 0.2, None],
            snow_in_hr=[0.8, 0.0, 0.4, 0.0],
        )

    def at(self, hours):
        return self.forecast.at((1000 + hours) * H)

    def test_wind_is_the_stronger_of_the_two_hours_around_the_eta(self):
        self.assertEqual(self.at(0.3).wind_mph, 20)
        self.assertEqual(self.at(1.3).wind_mph, 20)

    def test_rain_and_snow_come_from_the_hour_that_contains_the_eta(self):
        # Totals are stamped at the end of their hour.
        self.assertEqual(self.at(0.3).rain_in_hr, 0.1)
        self.assertEqual(self.at(1).rain_in_hr, 0.2)
        self.assertEqual(self.at(1.99).snow_in_hr, 0.4)

    def test_missing_or_uncovered_hours_are_errors_not_good_weather(self):
        for hours in (-1, 2.5, 3, 50):
            with self.subTest(hours=hours), self.assertRaises(UpstreamError):
                self.at(hours)

    def test_values_are_rounded_to_what_is_shown(self):
        noisy = Forecast("UTC", 0, [34.96, 34.94], [0, 0.1 + 0.2], [0, 0.996])
        self.assertEqual(noisy.at(0).wind_mph, 35.0)
        self.assertEqual(noisy.at(0).rain_in_hr, 0.3)
        self.assertEqual(noisy.at(0).snow_in_hr, 1.0)
