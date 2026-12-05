"""Pipeline and endpoint tests with every third-party API mocked."""

from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from routing import clients, geo
from routing.clients import forecast as real_forecast

ORIGIN = clients.Place("Origin, US", 40.0, -100.0)
DEST = clients.Place("Dest, US", 40.0, -98.0)


def encode(coords, precision=6):
    """Minimal polyline encoder (inverse of geo.decode_polyline)."""
    out, prev = [], (0, 0)
    for lon, lat in coords:
        ilat, ilon = round(lat * 10**precision), round(lon * 10**precision)
        for delta in (ilat - prev[0], ilon - prev[1]):
            v = ~(delta << 1) if delta < 0 else delta << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        prev = (ilat, ilon)
    return "".join(out)


def raw_route(lat_offset: float, seconds_per_seg: float = 60) -> clients.RawRoute:
    """An east-west route from ORIGIN to DEST bowing north by lat_offset degrees."""
    n = 40
    coords = [(-100 + 2 * i / n, 40 + lat_offset * (1 - abs(2 * i / n - 1))) for i in range(n + 1)]
    return clients.RawRoute(encode(coords), [seconds_per_seg] * n)


def calm_forecast(points, start, hours, windy_lat_above=None):
    out = []
    for lon, lat in points:
        wind = 50.0 if windy_lat_above is not None and lat > windy_lat_above else 5.0
        n = hours + 1
        out.append(clients.HourlyWeather(start, [wind] * n, [wind + 5] * n, [0.0] * n, [0.0] * n))
    return out


class PlanApiBase(SimpleTestCase):
    """Mocks geocoding, OSRM (fastest route bows north into wind) and Open-Meteo."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.body = {
            "origin": "Origin",
            "destination": "Dest",
            "departure": (timezone.now() + timedelta(hours=1)).isoformat(),
            "load_lb": 35_000,
            "interval_mi": 10,
        }
        patches = [
            mock.patch.object(clients, "geocode", side_effect=lambda q: ORIGIN if q == "Origin" else DEST),
            mock.patch.object(clients, "osrm_routes", side_effect=self.fake_osrm),
            mock.patch.object(clients, "forecast", side_effect=lambda p, s, h: calm_forecast(p, s, h, windy_lat_above=40.15)),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def fake_osrm(waypoints, alternatives=0):
        if len(waypoints) == 2:
            # Fastest route bows north into 50 mph wind; the alternative stays south.
            return [raw_route(0.6, 50), raw_route(-0.3, 70)]
        return [raw_route(-0.6, 80)]


class PlanEndpointTest(PlanApiBase):
    def test_three_routes_and_recommendation_avoids_wind(self):
        resp = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["routes"]), 3)
        fastest = data["routes"][0]
        # 50 mph wind with a 35,000 lb load is No Travel.
        self.assertGreater(fastest["miles_by_risk"]["NO_TRAVEL"], 0)
        self.assertNotEqual(data["recommended_route_id"], 0)
        self.assertEqual(sorted(r["rank"] for r in data["routes"]), [1, 2, 3])
        self.assertTrue(data["recommendation_reason"])

    def test_checkpoint_fields_and_eta(self):
        data = self.client.post("/api/plan/", self.body, format="json").json()
        route = data["routes"][1]
        cps = route["checkpoints"]
        self.assertEqual(cps[0]["mile"], 0)
        self.assertEqual(cps[1]["mile"], 10)
        self.assertAlmostEqual(cps[-1]["mile"], route["distance_mi"], delta=0.1)
        self.assertAlmostEqual(sum(c["segment_mi"] for c in cps), route["distance_mi"], delta=0.2)
        self.assertEqual(cps[0]["eta"], data["departure"])
        self.assertTrue(all(a["elapsed_s"] < b["elapsed_s"] for a, b in zip(cps, cps[1:])))
        self.assertEqual(set(cps[0]), {
            "lon", "lat", "mile", "elapsed_s", "eta", "forecast_hour", "wind_mph", "gust_mph",
            "rain_in_hr", "snow_in_hr", "risk", "risk_score", "reasons", "segment_mi",
        })

    def test_interval_changes_checkpoint_count(self):
        counts = {}
        for interval in (10, 25, 50):
            self.body["interval_mi"] = interval
            counts[interval] = len(self.client.post("/api/plan/", self.body, format="json").json()["routes"][1]["checkpoints"])
        self.assertGreater(counts[10], counts[25])
        self.assertGreater(counts[25], counts[50])

    def test_heatmap_has_49_hours_per_point(self):
        heat = self.client.post("/api/plan/", self.body, format="json").json()["heatmap"]
        self.assertEqual(heat["hours"], 49)
        self.assertTrue(heat["points"])
        self.assertTrue(all(len(p["index"]) == 49 for p in heat["points"]))

    def test_checkpoints_and_heatmap_share_unique_lattice_locations(self):
        with mock.patch.object(clients, "forecast", side_effect=calm_forecast) as forecast:
            response = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        forecast.assert_called_once()
        locations, _, _ = forecast.call_args.args
        self.assertEqual(len(locations), len(set(locations)))

        grid = {(point["lon"], point["lat"]) for point in data["heatmap"]["points"]}
        checkpoint_cells = {
            (round(cp["lon"] * 4) / 4, round(cp["lat"] * 4) / 4)
            for route in data["routes"]
            for cp in route["checkpoints"]
        }
        self.assertLessEqual(len(grid), 200)
        self.assertEqual(set(locations), grid | checkpoint_cells)

    def test_inch_rain_and_showers_determine_risk_with_high_gusts(self):
        def meteo_response(url, *, params, **kwargs):
            locations = len(params["latitude"].split(","))
            hourly = {
                "wind_speed_10m": [24] * 50,
                "wind_gusts_10m": [60] * 50,
                "rain": [0.125] * 50,
                "showers": [0.125] * 50,
                "snowfall": [0] * 50,
            }
            return mock.Mock(status_code=200, ok=True, json=lambda: [{"hourly": hourly}] * locations)

        with (
            mock.patch.object(clients, "forecast", new=real_forecast),
            mock.patch.object(clients.requests, "get", side_effect=meteo_response),
        ):
            response = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        checkpoint = response.json()["routes"][0]["checkpoints"][0]
        self.assertEqual(checkpoint["rain_in_hr"], 0.25)
        self.assertEqual(checkpoint["gust_mph"], 60)
        self.assertEqual(checkpoint["risk"], "HIGH")
        self.assertEqual(checkpoint["reasons"], ["Rain 0.25 in/hr"])

    def test_every_route_blocked_still_recommends_and_warns(self):
        def windy_forecast(points, start, hours):
            return calm_forecast(points, start, hours, windy_lat_above=-90)

        with mock.patch.object(clients, "forecast", side_effect=windy_forecast):
            response = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        routes = data["routes"]
        self.assertTrue(all(route["miles_by_risk"]["NO_TRAVEL"] > 0 for route in routes))
        best = min(routes, key=lambda route: route["miles_by_risk"]["NO_TRAVEL"])
        self.assertTrue(data["has_no_travel"])
        self.assertEqual(data["recommended_route_id"], best["id"])
        self.assertEqual(best["rank"], 1)

    def test_validation_errors(self):
        for field, value in [("interval_mi", 15), ("load_lb", -1), ("departure", "2001-01-01T00:00:00Z")]:
            with self.subTest(field=field):
                resp = self.client.post("/api/plan/", {**self.body, field: value}, format="json")
                self.assertEqual(resp.status_code, 400)
                self.assertIn(field, resp.json())

    def test_unknown_place(self):
        with mock.patch.object(clients, "geocode", return_value=None):
            resp = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("origin", resp.json())

    def test_upstream_failure_is_502(self):
        with mock.patch.object(clients, "osrm_routes", side_effect=clients.UpstreamError("down")):
            resp = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(resp.status_code, 502)

    def test_no_route_is_422(self):
        with mock.patch.object(clients, "osrm_routes", return_value=[]):
            resp = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(resp.status_code, 422)


class OpenMeteoClientTest(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_parses_multi_location_and_sums_rain_and_showers(self):
        start = timezone.now().replace(minute=0, second=0, microsecond=0)
        hourly = {"wind_speed_10m": [10, None], "wind_gusts_10m": [15, 20], "rain": [0.1, 0], "showers": [0.05, 0], "snowfall": [0, 0.4]}
        payload = [{"hourly": hourly}, {"hourly": hourly}]
        resp = mock.Mock(status_code=200, ok=True, json=mock.Mock(return_value=payload))
        with mock.patch("routing.clients.requests.get", return_value=resp) as get:
            series = clients.forecast([(-100, 40), (-99, 41)], start, 1)
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["precipitation_unit"], "inch")
        self.assertEqual(params["wind_speed_unit"], "mph")
        self.assertEqual(len(series), 2)
        self.assertAlmostEqual(series[0].rain_in[0], 0.15)
        self.assertEqual(series[0].wind_mph, [10, 0.0])
        self.assertEqual(series[0].snow_in[1], 0.4)

    def test_hour_index_rounds_to_nearest_and_clamps(self):
        start = timezone.now().replace(minute=0, second=0, microsecond=0)
        wx = clients.HourlyWeather(start, [0] * 5, [0] * 5, [0] * 5, [0] * 5)
        self.assertEqual(wx.hour_index(start + timedelta(minutes=29)), 0)
        self.assertEqual(wx.hour_index(start + timedelta(minutes=31)), 1)
        self.assertEqual(wx.hour_index(start + timedelta(hours=10)), 4)

    def test_error_payload_raises(self):
        resp = mock.Mock(status_code=400, ok=False, json=mock.Mock(return_value={"error": True, "reason": "bad"}))
        with mock.patch("routing.clients.requests.get", return_value=resp):
            with self.assertRaises(clients.UpstreamError):
                clients.forecast([(-100, 40)], timezone.now(), 1)


class OsrmClientTest(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_flattens_leg_annotations(self):
        payload = {"code": "Ok", "routes": [{"geometry": "abc", "legs": [{"annotation": {"duration": [1, 2]}}, {"annotation": {"duration": [3]}}]}]}
        resp = mock.Mock(status_code=200, ok=True, json=mock.Mock(return_value=payload))
        with mock.patch("routing.clients.requests.get", return_value=resp), mock.patch.object(clients._osrm_throttle, "wait"):
            routes = clients.osrm_routes([(0, 0), (1, 1), (2, 2)])
        self.assertEqual(routes[0].segment_seconds, [1, 2, 3])

    def test_results_are_cached(self):
        payload = {"code": "Ok", "routes": []}
        resp = mock.Mock(status_code=200, ok=True, json=mock.Mock(return_value=payload))
        with mock.patch("routing.clients.requests.get", return_value=resp) as get, mock.patch.object(clients._osrm_throttle, "wait"):
            clients.osrm_routes([(0, 0), (1, 1)])
            clients.osrm_routes([(0, 0), (1, 1)])
        self.assertEqual(get.call_count, 1)


class ReviewRegressionTest(PlanApiBase):
    """Edge cases raised in code review."""

    def test_departure_beyond_forecast_range(self):
        body = {**self.body, "departure": (timezone.now() + timedelta(days=8)).isoformat()}
        self.assertEqual(self.client.post("/api/plan/", body, format="json").status_code, 400)

    def test_non_utc_departure_offset_is_respected(self):
        dep = (timezone.now() + timedelta(hours=2)).astimezone(timezone.get_fixed_timezone(-300))
        data = self.client.post("/api/plan/", {**self.body, "departure": dep.isoformat()}, format="json").json()
        self.assertEqual(data["routes"][0]["checkpoints"][0]["eta"], dep.astimezone(timezone.UTC).isoformat())

    def test_weather_is_read_at_each_checkpoint_eta(self):
        def storm_later(points, start, hours):
            # Calm for the first hour after `start`, 60 mph afterwards.
            n = hours + 1
            wind = [5.0] + [60.0] * (n - 1)
            return [clients.HourlyWeather(start, wind, wind, [0.0] * n, [0.0] * n) for _ in points]

        with mock.patch.object(clients, "forecast", side_effect=storm_later):
            data = self.client.post("/api/plan/", {**self.body, "departure": self._on_the_hour()}, format="json").json()
        cps = data["routes"][0]["checkpoints"]
        self.assertEqual(cps[0]["risk"], "LOW")  # ETA = departure, forecast hour 0
        self.assertEqual(cps[-1]["risk"], "NO_TRAVEL")  # hours later, inside the storm

    def test_same_place_is_422(self):
        with mock.patch.object(clients, "osrm_routes", return_value=[clients.RawRoute(encode([(-100, 40), (-100, 40.001)]), [5])]):
            self.assertEqual(self.client.post("/api/plan/", self.body, format="json").status_code, 422)

    def test_failed_detour_keeps_existing_routes(self):
        def flaky(waypoints, alternatives=0):
            if len(waypoints) == 3:
                raise clients.UpstreamError("via point unroutable")
            return [raw_route(0.6, 50)]

        with mock.patch.object(clients, "osrm_routes", side_effect=flaky):
            resp = self.client.post("/api/plan/", self.body, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["routes"]), 1)

    @staticmethod
    def _on_the_hour():
        return (timezone.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0).isoformat()


class DetourDedupTest(SimpleTestCase):
    def test_duplicate_and_overlong_detours_are_rejected(self):
        def osrm(waypoints, alternatives=0):
            if len(waypoints) == 2:
                return [raw_route(0.3)]
            return [raw_route(0.3), raw_route(5.0)]  # same corridor; and far too long

        with mock.patch.object(clients, "osrm_routes", side_effect=osrm):
            from routing.planner import find_routes

            self.assertEqual(len(find_routes(ORIGIN, DEST)), 1)

    def test_detours_stop_when_the_time_budget_is_spent(self):
        from routing import planner

        calls = []

        def osrm(waypoints, alternatives=0):
            calls.append(waypoints)
            return [raw_route(0.3)]

        clock = iter([0.0, planner.DETOUR_BUDGET_S + 1])
        with mock.patch.object(clients, "osrm_routes", side_effect=osrm), \
                mock.patch.object(planner.time, "monotonic", side_effect=lambda: next(clock)):
            self.assertEqual(len(planner.find_routes(ORIGIN, DEST)), 1)
        self.assertEqual(len(calls), 1)  # only the primary request; no detours after the budget


class SettingsTest(SimpleTestCase):
    def test_api_answers_json_to_a_browser_accept_header(self):
        resp = self.client.get("/api/health/", HTTP_ACCEPT="text/html,application/xhtml+xml,*/*")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/json")


class UpstreamParsingTest(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_non_json_body_raises_upstream_error(self):
        resp = mock.Mock(status_code=403, ok=False, json=mock.Mock(side_effect=ValueError("html")))
        with mock.patch("routing.clients.requests.get", return_value=resp), mock.patch.object(clients._nominatim_throttle, "wait"):
            with self.assertRaises(clients.UpstreamError):
                clients.geocode("x")

    def test_nominatim_error_object_raises_upstream_error(self):
        resp = mock.Mock(status_code=400, ok=False, json=mock.Mock(return_value={"error": "bad"}))
        with mock.patch("routing.clients.requests.get", return_value=resp), mock.patch.object(clients._nominatim_throttle, "wait"):
            with self.assertRaises(clients.UpstreamError):
                clients.geocode("x")

    def test_truncated_forecast_raises(self):
        hourly = {v: [0] for v in clients.HOURLY_VARS}
        resp = mock.Mock(status_code=200, ok=True, json=mock.Mock(return_value={"hourly": hourly}))
        with mock.patch("routing.clients.requests.get", return_value=resp):
            with self.assertRaises(clients.UpstreamError):
                clients.forecast([(-100, 40)], timezone.now(), 5)


class HeatmapEdgeTest(PlanApiBase):
    def test_severe_top_edge_stays_below_no_travel_after_rounding(self):
        def edge(points, start, hours):
            n = hours + 1
            return [clients.HourlyWeather(start, [0.0] * n, [0.0] * n, [1.0] * n, [0.0] * n) for _ in points]

        with mock.patch.object(clients, "forecast", side_effect=edge):
            data = self.client.post("/api/plan/", self.body, format="json").json()
        self.assertEqual(data["routes"][0]["checkpoints"][0]["risk"], "SEVERE")
        self.assertTrue(all(3 <= v < 4 for p in data["heatmap"]["points"] for v in p["index"]))
