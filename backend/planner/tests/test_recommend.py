from django.test import SimpleTestCase

from planner.recommend import duration_text, recommend, score_route
from planner.risk import Risk

HOUR = 3600
L, M, H, S, N = Risk


def route(name, *stretches, hours=10):
    return score_route(name, stretches, hours * HOUR)


def deciders(*routes):
    return [reason["decided_by"] for reason in recommend(routes)[1]["reasons"]]


def order(*routes):
    return "".join(score.route_id for score in recommend(routes)[0])


class RankingOrder(SimpleTestCase):
    def test_1_fewest_severe_miles_beats_everything_below_it(self):
        a = route("A", (S, 10), (L, 90), hours=5)
        b = route("B", (S, 9), (H, 91), hours=9)
        self.assertEqual(order(a, b), "BA")

    def test_2_fewest_high_miles_when_severe_ties(self):
        a = route("A", (H, 20), (L, 80), hours=5)
        b = route("B", (H, 10), (M, 90), hours=9)
        self.assertEqual(order(a, b), "BA")
        self.assertEqual(deciders(a, b), ["high_miles"])

    def test_3_lowest_average_when_severe_and_high_tie(self):
        a = route("A", (M, 50), (L, 50), hours=5)
        b = route("B", (M, 40), (L, 60), hours=9)
        self.assertEqual(order(a, b), "BA")

    def test_4_shortest_time_when_all_risk_ties(self):
        a = route("A", (L, 100), hours=6)
        b = route("B", (L, 120), hours=5)
        self.assertEqual(order(a, b), "BA")
        self.assertEqual(deciders(a, b), ["travel_time"])

    def test_average_is_weighted_by_miles(self):
        self.assertEqual(route("A", (L, 75), (S, 25)).average_risk, 0.75)


class DurationText(SimpleTestCase):
    def test_wording(self):
        texts = [duration_text(minutes) for minutes in (45, 120, 125)]
        self.assertEqual(texts, ["45 min", "2 h", "2 h 5 min"])


class NoTravel(SimpleTestCase):
    def test_any_no_travel_loses_to_none_even_with_many_severe_miles(self):
        a = route("A", (N, 0.1), (L, 99.9), hours=1)
        b = route("B", (S, 500), hours=20)
        ranked, advice = recommend([a, b])
        self.assertEqual(ranked[0].route_id, "B")
        self.assertFalse(advice["do_not_travel"])
        self.assertEqual(advice["reasons"][0]["decided_by"], "no_travel_miles")

    def test_do_not_travel_when_every_route_has_some(self):
        a, b = route("A", (N, 30), (L, 70)), route("B", (N, 5), (S, 95))
        ranked, advice = recommend([a, b])
        self.assertEqual(ranked[0].route_id, "B")
        self.assertTrue(advice["do_not_travel"])


class Explanation(SimpleTestCase):
    def test_each_other_route_gets_the_measure_it_lost_on(self):
        a = route("A", (H, 45), (L, 55), hours=5)
        b = route("B", (L, 100), hours=6.2)
        c = route("C", (L, 130), hours=7)
        ranked, advice = recommend([a, b, c])
        self.assertEqual([score.route_id for score in ranked], ["B", "C", "A"])
        self.assertEqual(
            [reason["text"] for reason in advice["reasons"]],
            [
                "Beats Route C on travel time: 6 h 12 min against 7 h.",
                "Beats Route A on High miles: 0.0 mi against 45.0 mi.",
            ],
        )
        self.assertEqual(
            advice["tradeoff"], "It takes 1 h 12 min longer than the fastest, Route A."
        )

    def test_single_route_and_exact_tie(self):
        self.assertEqual(deciders(route("A", (L, 1))), [])
        self.assertEqual(deciders(route("A", (L, 1)), route("B", (L, 1))), [None])
