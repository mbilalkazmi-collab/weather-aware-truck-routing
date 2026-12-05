"""Opt-in integration check against the public routing and weather services."""

import os
from datetime import timedelta
from unittest import skipUnless

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient


@skipUnless(os.environ.get("LIVE_SMOKE") == "1", "Set LIVE_SMOKE=1 to use live APIs.")
class LivePlanSmokeTest(SimpleTestCase):
    def test_chicago_to_denver(self):
        departure = (timezone.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        response = APIClient().post("/api/plan/", {
            "origin": "Chicago, IL",
            "destination": "Denver, CO",
            "departure": departure.isoformat(),
            "load_lb": 42_000,
            "interval_mi": 25,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        plan = response.json()
        self.assertEqual(len(plan["routes"]), 3)
        for route in plan["routes"]:
            with self.subTest(route=route["id"]):
                self.assertGreater(len(route["checkpoints"]), 2)
                self.assertEqual(route["checkpoints"][0]["mile"], 0)
                self.assertEqual(route["checkpoints"][-1]["mile"], route["distance_mi"])
        self.assertEqual(
            [route["id"] for route in plan["routes"] if route["rank"] == 1],
            [plan["recommended_route_id"]],
        )
        self.assertTrue(plan["recommendation_reason"])
