from django.test import SimpleTestCase

from routing import geo

MI = geo.METERS_PER_MILE


def straight_path(miles: float, mph: float = 50) -> geo.Path:
    """A path along the equator with 1-mile segments driven at `mph`."""
    deg_per_mile = MI / (geo.EARTH_RADIUS_M * 3.141592653589793 / 180)
    n = int(miles)
    coords = [(i * deg_per_mile, 0.0) for i in range(n + 1)]
    return geo.build_path(coords, [3600 / mph] * n, max_speed_mph=1000)


class PolylineTest(SimpleTestCase):
    def test_decode_known_polyline5(self):
        # Example from Google's polyline algorithm docs.
        coords = geo.decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
        expected = [(-120.2, 38.5), (-120.95, 40.7), (-126.453, 43.252)]
        for (lon, lat), (elon, elat) in zip(coords, expected, strict=True):
            self.assertAlmostEqual(lon, elon, places=5)
            self.assertAlmostEqual(lat, elat, places=5)

    def test_haversine_one_degree_latitude(self):
        self.assertAlmostEqual(geo.haversine_m((0, 0), (0, 1)) / 1000, 111.19, places=1)


class BuildPathTest(SimpleTestCase):
    def test_speed_cap_slows_fast_segments_only(self):
        coords = [(0, 0), (0, 0.1), (0, 0.2)]
        seg_m = geo.haversine_m(coords[0], coords[1])
        fast, slow = seg_m / 40, seg_m / 10  # 40 m/s (~89 mph) and 10 m/s (~22 mph)
        path = geo.build_path(coords, [fast, slow], max_speed_mph=65)
        capped = seg_m / (65 * MI / 3600)
        self.assertAlmostEqual(path.cum_s[1], capped, places=3)
        self.assertAlmostEqual(path.cum_s[2] - path.cum_s[1], slow, places=3)


class SamplingTest(SimpleTestCase):
    def test_checkpoints_every_interval_plus_destination(self):
        path = straight_path(100)
        for interval, expected_miles in [
            (10, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]),
            (25, [0, 25, 50, 75, 100]),
            (50, [0, 50, 100]),
        ]:
            with self.subTest(interval=interval):
                samples = geo.sample_checkpoints(path, interval)
                self.assertEqual([round(s.distance_m / MI, 3) for s in samples], expected_miles)

    def test_destination_added_when_not_on_interval(self):
        path = straight_path(57)
        for interval, expected in [
            (10, [0, 10, 20, 30, 40, 50, 57]),
            (25, [0, 25, 50, 57]),
            (50, [0, 50, 57]),
        ]:
            with self.subTest(interval=interval):
                samples = geo.sample_checkpoints(path, interval)
                self.assertEqual([round(s.distance_m / MI, 3) for s in samples], expected)

    def test_segments_sum_to_route_length(self):
        path = straight_path(60)
        for interval in (10, 25, 50):
            samples = geo.sample_checkpoints(path, interval)
            self.assertAlmostEqual(sum(s.segment_m for s in samples), path.length_m, places=3)

    def test_segment_attribution_is_half_way_each_side(self):
        samples = geo.sample_checkpoints(straight_path(60), 25)
        self.assertEqual([round(s.segment_m / MI, 3) for s in samples], [12.5, 25, 17.5, 5])

    def test_eta_interpolates_cumulative_duration(self):
        samples = geo.sample_checkpoints(straight_path(100, mph=50), 25)
        self.assertEqual([round(s.elapsed_s) for s in samples], [0, 1800, 3600, 5400, 7200])

    def test_short_route_gets_start_and_end(self):
        samples = geo.sample_checkpoints(straight_path(3), 10)
        self.assertEqual(len(samples), 2)

    def test_eta_mid_segment(self):
        path = geo.build_path([(0, 0), (0, 1)], [1000], max_speed_mph=1000)
        point, elapsed = path.at_distance(path.length_m / 4)
        self.assertAlmostEqual(elapsed, 250)
        self.assertAlmostEqual(point[1], 0.25)

    def test_eta_across_segments_with_different_speeds(self):
        # The first 17 miles take 30 minutes, and the next 40 take 80 minutes.
        deg_per_mile = MI / geo.haversine_m((0, 0), (0, 1))
        path = geo.build_path(
            [(0, 0), (0, 17 * deg_per_mile), (0, 57 * deg_per_mile)],
            [1800, 4800],
            max_speed_mph=65,
        )
        samples = geo.sample_checkpoints(path, 25)
        self.assertEqual([round(s.elapsed_s) for s in samples], [0, 2760, 5760, 6600])


class RemoveLoopsTest(SimpleTestCase):
    def test_out_and_back_spur_is_removed_with_its_time(self):
        # A -> B -> S1 -> S2 -> S1 -> B -> C : the spur B..S2..B is cut.
        a, b, s1, s2, c = (0, 0), (0, 1), (1, 1), (2, 1), (0, 2)
        coords, secs = geo.remove_loops([a, b, s1, s2, s1, b, c], [10, 1, 2, 2, 1, 20])
        self.assertEqual(coords, [a, b, c])
        self.assertEqual(secs, [10, 20])

    def test_simple_path_unchanged(self):
        coords = [(0, 0), (0, 1), (1, 1)]
        self.assertEqual(geo.remove_loops(coords, [1, 2]), (coords, [1, 2]))


class ThinTest(SimpleTestCase):
    def test_keeps_ends_and_drops_close_vertices(self):
        coords = [(0, 0), (0, 0.0001), (0, 0.0002), (0, 0.01), (0, 0.0101)]
        self.assertEqual(geo.thin(coords, 500), [(0, 0), (0, 0.01), (0, 0.0101)])
