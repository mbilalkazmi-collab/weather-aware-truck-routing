from django.test import SimpleTestCase

from routing.risk import Risk, apply_load_rules, assess, classify_rain, classify_snow, classify_wind, continuous_index


class WindBandsTest(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, Risk.LOW),
            (24.9, Risk.LOW), (25, Risk.MODERATE), (25.1, Risk.MODERATE),
            (34.9, Risk.MODERATE), (35, Risk.HIGH), (35.1, Risk.HIGH),
            (44.9, Risk.HIGH), (45, Risk.SEVERE), (45.1, Risk.SEVERE),
            (54.9, Risk.SEVERE), (55, Risk.NO_TRAVEL), (55.1, Risk.NO_TRAVEL),
            (80, Risk.NO_TRAVEL),
        ]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph), expected)


class RainBandsTest(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, Risk.LOW),
            (0.099, Risk.LOW), (0.10, Risk.MODERATE), (0.101, Risk.MODERATE),
            (0.249, Risk.MODERATE), (0.25, Risk.HIGH), (0.251, Risk.HIGH),
            (0.499, Risk.HIGH), (0.50, Risk.SEVERE), (0.501, Risk.SEVERE),
            (0.999, Risk.SEVERE), (1.00, Risk.SEVERE), (1.001, Risk.NO_TRAVEL),
        ]
        for inches, expected in cases:
            with self.subTest(inches=inches):
                self.assertEqual(classify_rain(inches), expected)


class SnowBandsTest(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, Risk.LOW),
            (0.49, Risk.LOW), (0.5, Risk.MODERATE), (0.51, Risk.MODERATE),
            (0.99, Risk.MODERATE), (1.0, Risk.HIGH), (1.01, Risk.HIGH),
            (1.99, Risk.HIGH), (2.0, Risk.SEVERE), (2.01, Risk.SEVERE),
            (2.99, Risk.SEVERE), (3.0, Risk.SEVERE), (3.01, Risk.NO_TRAVEL),
        ]
        for inches, expected in cases:
            with self.subTest(inches=inches):
                self.assertEqual(classify_snow(inches), expected)


class LoadRulesTest(SimpleTestCase):
    def test_rules(self):
        cases = [
            # (wind, load, expected)
            (55, 0, Risk.NO_TRAVEL),             # >= 55 mph: No Travel for any load
            (45, 29_999, None),
            (45, 30_000, None),
            (54.9, 30_000, None),                # 30,000 is not > 30,000
            (45, 30_001, Risk.NO_TRAVEL),
            (54.9, 30_001, Risk.NO_TRAVEL),
            (44.9, 30_001, None),                # below 45, and not > 40,000
            (35, 39_999, None),
            (35, 40_000, None),                  # 40,000 is not > 40,000
            (35, 40_001, Risk.SEVERE),
            (44.9, 40_001, Risk.SEVERE),
            (34.9, 80_000, None),
            (45, 40_001, Risk.NO_TRAVEL),        # heavier rule does not downgrade to Severe
        ]
        for wind, load, expected in cases:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(apply_load_rules(wind, load), expected)


class AssessTest(SimpleTestCase):
    def test_worst_condition_wins(self):
        result = assess(wind_mph=30, rain_in_hr=0.3, snow_in_hr=0.6, load_lb=10_000)
        self.assertEqual(result.risk, Risk.HIGH)
        self.assertEqual(result.reasons, ["Rain 0.30 in/hr"])

    def test_low_has_no_reasons(self):
        self.assertEqual(assess(5, 0, 0, 80_000), assess(5, 0, 0, 0))
        self.assertEqual(assess(5, 0, 0, 0).reasons, [])

    def test_load_escalates_high_wind_to_severe(self):
        self.assertEqual(assess(40, 0, 0, 40_000).risk, Risk.HIGH)
        heavy = assess(40, 0, 0, 45_000)
        self.assertEqual(heavy.risk, Risk.SEVERE)
        self.assertIn("Wind 40 mph with 45,000 lb load", heavy.reasons)

    def test_load_escalates_severe_wind_to_no_travel(self):
        self.assertEqual(assess(50, 0, 0, 30_000).risk, Risk.SEVERE)
        self.assertEqual(assess(50, 0, 0, 35_000).risk, Risk.NO_TRAVEL)

    def test_load_rule_never_lowers_risk(self):
        # Snow already No Travel; the Severe load rule must not reduce it.
        self.assertEqual(assess(40, 0, 3.5, 45_000).risk, Risk.NO_TRAVEL)

    def test_extreme_wind_reason_not_duplicated(self):
        self.assertEqual(assess(60, 0, 0, 80_000).reasons, ["Wind 60 mph"])

    def test_ties_list_every_driver(self):
        result = assess(36, 0.3, 1.5, 0)
        self.assertEqual(result.risk, Risk.HIGH)
        self.assertEqual(len(result.reasons), 3)


class ContinuousIndexTest(SimpleTestCase):
    def test_band_edges_map_to_integers(self):
        self.assertEqual(continuous_index(0, 0, 0), 0)
        self.assertAlmostEqual(continuous_index(12.5, 0, 0), 0.5)
        self.assertEqual(continuous_index(25, 0, 0), 1)
        self.assertEqual(continuous_index(0, 0.25, 0), 2)
        self.assertEqual(continuous_index(0, 0, 2.0), 3)
        self.assertEqual(continuous_index(60, 0, 0), 4)

    def test_rain_and_snow_severe_top_edge_stays_below_no_travel(self):
        self.assertLess(continuous_index(0, 1.00, 0), 4)
        self.assertGreaterEqual(continuous_index(0, 1.00, 0), 3)
        self.assertEqual(continuous_index(0, 1.01, 0), 4)
        self.assertLess(continuous_index(0, 0, 3.0), 4)
        self.assertEqual(continuous_index(0, 0, 3.1), 4)

    def test_floor_matches_discrete_band_for_rain_and_snow(self):
        for i in range(0, 130):
            rain, snow = i / 100, i * 3 / 100
            self.assertEqual(min(int(continuous_index(0, rain, 0)), 4), classify_rain(rain), rain)
            self.assertEqual(min(int(continuous_index(0, 0, snow)), 4), classify_snow(snow), snow)

    def test_floor_matches_discrete_band(self):
        for mph in range(0, 70):
            self.assertEqual(min(int(continuous_index(mph, 0, 0)), 4), classify_wind(mph))
