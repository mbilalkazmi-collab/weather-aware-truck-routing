from django.test import SimpleTestCase

from routing.recommend import explain, rank, summarize
from routing.risk import Risk

L, M, H, S, N = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL


def order(*summaries):
    return [s.route_id for s in rank(list(summaries))]


class SummarizeTest(SimpleTestCase):
    def test_miles_and_weighted_average(self):
        s = summarize(0, [(L, 10), (H, 10), (S, 5), (L, 25)], duration_s=3600)
        self.assertEqual(s.miles_by_risk[L], 35)
        self.assertEqual(s.miles_by_risk[H], 10)
        self.assertEqual(s.miles_by_risk[N], 0)
        self.assertAlmostEqual(s.avg_risk, (2 * 10 + 3 * 5) / 50)


class RankTest(SimpleTestCase):
    def test_fewest_severe_beats_faster(self):
        a = summarize(0, [(S, 10), (L, 90)], 3600)
        b = summarize(1, [(H, 50), (L, 50)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_no_travel_ranks_worse_than_any_severe(self):
        a = summarize(0, [(N, 1), (L, 99)], 3600)
        b = summarize(1, [(S, 100)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_fewest_high_when_severe_ties(self):
        a = summarize(0, [(H, 20), (L, 80)], 3600)
        b = summarize(1, [(H, 10), (M, 90)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_lowest_average_when_high_ties(self):
        a = summarize(0, [(M, 50), (L, 50)], 3600)
        b = summarize(1, [(M, 10), (L, 90)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_shortest_time_breaks_full_tie(self):
        a = summarize(0, [(L, 100)], 7200)
        b = summarize(1, [(L, 100)], 3600)
        self.assertEqual(order(a, b), [1, 0])

    def test_float_noise_does_not_decide(self):
        a = summarize(0, [(H, 10.0 + 1e-9), (L, 90)], 3600)
        b = summarize(1, [(H, 10.0), (L, 90)], 7200)
        self.assertEqual(order(a, b), [0, 1])

    def test_tiny_no_travel_tail_still_ranks_worse(self):
        # A 0.03 mi No Travel stretch at the destination must not round away.
        a = summarize(0, [(L, 100), (N, 0.03)], 3600)
        b = summarize(1, [(L, 120)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_no_travel_tie_falls_through_to_severe(self):
        a = summarize(0, [(N, 5), (S, 10), (L, 85)], 3600)
        b = summarize(1, [(N, 5), (S, 2), (L, 93)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_fewer_no_travel_miles_wins_when_both_routes_are_blocked(self):
        a = summarize(0, [(N, 2), (L, 98)], 3600)
        b = summarize(1, [(N, 1), (S, 99)], 7200)
        self.assertEqual(order(a, b), [1, 0])

    def test_average_rounded_to_hundredth_before_time_tiebreak(self):
        faster = summarize(0, [(M, 10.4), (L, 89.6)], 3600)
        slower = summarize(1, [(M, 10.1), (L, 89.9)], 7200)
        self.assertEqual(order(slower, faster), [0, 1])

    def test_stable_for_identical_routes(self):
        a = summarize(0, [(L, 100)], 3600)
        b = summarize(1, [(L, 100)], 3600)
        self.assertEqual(order(a, b), [0, 1])


class ExplainTest(SimpleTestCase):
    def test_names_deciding_criterion(self):
        best = summarize(1, [(H, 10), (L, 90)], 7200)
        other = summarize(0, [(S, 10), (L, 90)], 3600)
        self.assertIn("Fewest Severe miles", explain(best, other))

    def test_time_tiebreak_message(self):
        best = summarize(1, [(L, 100)], 3600)
        other = summarize(0, [(L, 100)], 5400)
        self.assertIn("30 min faster", explain(best, other))

    def test_sub_minute_difference(self):
        best = summarize(1, [(L, 100)], 3600)
        other = summarize(0, [(L, 100)], 3620)
        self.assertIn("under a minute faster", explain(best, other))

    def test_no_travel_and_average_messages(self):
        clean = summarize(1, [(L, 100)], 3600)
        blocked = summarize(0, [(N, 3), (L, 97)], 3600)
        self.assertIn("Fewest No Travel miles: 0.0 mi vs 3.0 mi", explain(clean, blocked))
        calmer = summarize(2, [(M, 10), (L, 90)], 3600)
        windier = summarize(3, [(M, 50), (L, 50)], 3600)
        self.assertIn("lower average risk (0.10 vs 0.50)", explain(calmer, windier))

    def test_single_route(self):
        self.assertEqual(explain(summarize(0, [(L, 1)], 60), None), "Only one route was found.")
